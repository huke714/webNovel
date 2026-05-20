"""多 AI 并行评审：主模型创作，其他已配置模型独立打分并给修改意见。"""

from __future__ import annotations

import asyncio
import json
import logging
import re
import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from webnovel_prompts import PromptTemplate, render_template
from webnovel_model_router import ModelRouter

from app.models import Book, Chapter, Volume
from app.config import get_settings
from app.services import ai_config_store as store
from app.services.router_factory import get_model_router
from app.workflows.outline.digest import format_compact_outline_digest
from webnovel_model_router.config import load_model_config
from webnovel_shared.schemas import DimensionScore, PeerReviewReport, ReviewerVerdict

logger = logging.getLogger(__name__)


def _parse_review_json(text: str) -> dict[str, Any]:
    text = (text or "").strip()
    if text.startswith("```"):
        text = re.sub(r"^```\w*\n?", "", text)
        text = re.sub(r"\n?```$", "", text)
    return json.loads(text)


def _verdict_from_data(
    spec: dict[str, Any],
    data: dict[str, Any],
) -> ReviewerVerdict:
    dims = [
        DimensionScore(
            dimension=str(d.get("dimension", "unknown")),
            score=float(d.get("score", 0)),
            details=str(d.get("details", "")),
            passed=bool(d.get("passed", True)),
        )
        for d in data.get("dimensions", [])
    ]
    suggestions = [str(s) for s in data.get("suggestions", []) if str(s).strip()]
    return ReviewerVerdict(
        provider=spec["provider"],
        model=spec["model"],
        label=spec.get("label") or spec["provider"],
        ok=True,
        overall_score=float(data.get("overall_score", 0)),
        summary=str(data.get("summary", "")),
        dimensions=dims,
        suggestions=suggestions,
    )


async def _run_one_reviewer(
    router: ModelRouter,
    spec: dict[str, Any],
    prompt: str,
) -> ReviewerVerdict:
    label = spec.get("label") or spec["provider"]
    try:
        resp = await router.complete_with_spec(
            spec,
            [{"role": "user", "content": prompt}],
            temperature=0.35,
            max_tokens=2048,
            response_format={"type": "json_object"},
        )
        data = _parse_review_json(resp.content)
        return _verdict_from_data(spec, data)
    except Exception as e:
        logger.warning("Peer review failed for %s: %s", label, e)
        return ReviewerVerdict(
            provider=spec["provider"],
            model=spec.get("model", ""),
            label=label,
            ok=False,
            error=str(e),
        )


def _merge_suggestions(reviews: list[ReviewerVerdict]) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for r in reviews:
        if not r.ok:
            continue
        for s in r.suggestions:
            key = s.strip()
            if key and key not in seen:
                seen.add(key)
                out.append(key)
    return out


def _consensus_score(reviews: list[ReviewerVerdict]) -> float:
    scores = [r.overall_score for r in reviews if r.ok and r.overall_score > 0]
    if not scores:
        return 0.0
    return round(sum(scores) / len(scores), 1)


def _ensure_peer_review_enabled() -> None:
    settings = get_settings()
    roles = store.get_effective_roles(load_model_config(settings.resolved_model_config_path()))
    if not roles.get("peer_review_enabled", True):
        raise ValueError("多 AI 评审已在设置中关闭，请在 AI 页开启")


async def run_parallel_review(
    router: ModelRouter,
    prompt: str,
    *,
    target_type: str,
    target_id: uuid.UUID | None = None,
) -> PeerReviewReport:
    _ensure_peer_review_enabled()
    reviewers = router.list_reviewers()
    if not reviewers:
        raise ValueError(
            "未配置评审 AI：请在「AI」页设置主创作模型，并至少为另一个模型填写 API Key 且勾选为评审"
        )
    tasks = [_run_one_reviewer(router, spec, prompt) for spec in reviewers]
    results = await asyncio.gather(*tasks)
    ok_reviews = list(results)
    return PeerReviewReport(
        target_type=target_type,
        target_id=target_id,
        creator_provider=router.creator_provider(),
        consensus_score=_consensus_score(ok_reviews),
        reviews=ok_reviews,
        merged_suggestions=_merge_suggestions(ok_reviews),
    )


async def review_chapter(
    db: AsyncSession,
    chapter: Chapter,
    *,
    content: str | None = None,
    router: ModelRouter | None = None,
) -> PeerReviewReport:
    router = router or get_model_router()
    text = (content if content is not None else chapter.content or "").strip()
    if not text:
        raise ValueError("章节正文为空，无法评审")

    book_r = await db.execute(select(Book).where(Book.id == chapter.book_id))
    book = book_r.scalar_one_or_none()
    if not book:
        raise ValueError("Book not found")

    snap = chapter.outline_snapshot or {}
    events = snap.get("core_events") or []
    prompt = render_template(
        PromptTemplate.CHAPTER_PEER_REVIEW,
        book_title=book.title,
        genre=book.genre,
        logline=book.logline or "",
        order_index=chapter.order_index,
        chapter_title=chapter.title or f"第{chapter.order_index}章",
        outline_events=events[:8],
        chapter_text=text[:12000],
    )
    return await run_parallel_review(
        router,
        prompt,
        target_type="chapter",
        target_id=chapter.id,
    )


async def review_book_outline(
    db: AsyncSession,
    book_id: uuid.UUID,
    *,
    router: ModelRouter | None = None,
) -> PeerReviewReport:
    router = router or get_model_router()
    book_r = await db.execute(select(Book).where(Book.id == book_id))
    book = book_r.scalar_one_or_none()
    if not book:
        raise ValueError("Book not found")

    ch_r = await db.execute(
        select(Chapter).where(Chapter.book_id == book_id).order_by(Chapter.order_index)
    )
    chapters = list(ch_r.scalars().all())
    if not chapters:
        raise ValueError("尚无章节大纲，无法评审")

    vol_r = await db.execute(select(Volume).where(Volume.book_id == book_id))
    volumes = list(vol_r.scalars().all())
    digest = format_compact_outline_digest(chapters, volumes, max_chapters=80)
    if len(digest) > 14000:
        digest = digest[:14000] + "\n…（后续章节已截断）"

    prompt = render_template(
        PromptTemplate.OUTLINE_PEER_REVIEW,
        book_title=book.title,
        genre=book.genre,
        logline=book.logline or "",
        target_words=book.target_words,
        outline_digest=digest,
    )
    return await run_parallel_review(
        router,
        prompt,
        target_type="outline",
        target_id=book_id,
    )
