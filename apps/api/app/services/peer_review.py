"""多 AI 连续性联合评审：主模型创作，其他已配置模型基于前文与长期设定并行评审。"""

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
from app.services.chapter_stage_context import resolve_stage_for_order
from app.services.memory import MemoryService
from app.services.router_factory import get_model_router
from app.workflows.outline.digest import format_compact_outline_digest
from webnovel_model_router.config import load_model_config
from webnovel_shared.constants import TaskType
from webnovel_shared.schemas import (
    CreatorInterpretationOut,
    DimensionScore,
    PeerReviewReport,
    ReviewerVerdict,
)

logger = logging.getLogger(__name__)

_CONTINUITY_SECTIONS = (
    "剧情连贯性",
    "人物合理性",
    "设定校验",
    "伏笔分析",
    "节奏分析",
    "阶段目标分析",
    "长期风险",
    "综合结论",
)

_SECTION_SCORE_KEYS: dict[str, list[str]] = {
    "剧情连贯性": ["剧情连贯性评分", "评分"],
    "人物合理性": ["人设稳定度评分", "评分"],
    "设定校验": ["设定稳定度评分", "评分"],
    "伏笔分析": ["当前悬念强度", "评分"],
    "节奏分析": ["节奏评分", "评分"],
    "阶段目标分析": ["阶段目标推进度", "评分"],
    "长期风险": ["风险等级", "评分"],
}

_SECTION_DIM_KEYS: dict[str, str] = {
    "剧情连贯性": "plot_continuity",
    "人物合理性": "character",
    "设定校验": "setting",
    "伏笔分析": "foreshadowing",
    "节奏分析": "pacing",
    "阶段目标分析": "stage_goal",
    "长期风险": "long_term",
    "综合结论": "overall",
}

_SUGGESTION_KEYS = (
    "修改建议",
    "修复建议",
    "优化建议",
    "建议推进伏笔",
    "建议补强内容",
    "后续建议",
    "存在问题",
    "冲突内容",
    "长期风险列表",
    "被遗忘伏笔",
)


def _parse_review_json(text: str) -> dict[str, Any]:
    text = (text or "").strip()
    if text.startswith("```"):
        text = re.sub(r"^```\w*\n?", "", text)
        text = re.sub(r"\n?```$", "", text)
    return json.loads(text)


def _is_continuity_format(data: dict[str, Any]) -> bool:
    return "综合结论" in data or "剧情连贯性" in data


def _extract_numeric_score(section: dict[str, Any], keys: list[str]) -> float:
    for key in keys:
        val = section.get(key)
        if val is None:
            continue
        if isinstance(val, (int, float)):
            return float(val)
        m = re.search(r"(\d+(?:\.\d+)?)", str(val))
        if m:
            return float(m.group(1))
    return 0.0


def _normalize_score(score: float) -> float:
    if score <= 0:
        return 0.0
    if score <= 10:
        return round(score * 10, 1)
    return round(min(score, 100.0), 1)


def _collect_section_suggestions(section: dict[str, Any], prefix: str) -> list[str]:
    out: list[str] = []
    for key in _SUGGESTION_KEYS:
        val = section.get(key)
        if isinstance(val, str) and val.strip():
            out.append(f"[{prefix}] {val.strip()}")
        elif isinstance(val, list):
            for item in val:
                s = str(item).strip()
                if s:
                    out.append(f"[{prefix}] {s}")
    for key in ("原因分析", "偏离分析", "当前伏笔状态", "主线推进度", "水文风险"):
        val = section.get(key)
        if isinstance(val, str) and len(val.strip()) > 20:
            out.append(f"[{prefix}] {val.strip()[:200]}")
    return out


def _verdict_from_continuity_data(
    spec: dict[str, Any],
    data: dict[str, Any],
) -> ReviewerVerdict:
    conclusion = data.get("综合结论") or {}
    if not isinstance(conclusion, dict):
        conclusion = {}

    overall_raw = _extract_numeric_score(conclusion, ["本章综合评分", "评分", "overall_score"])
    overall = _normalize_score(overall_raw)

    dims: list[DimensionScore] = []
    for sec_name in _CONTINUITY_SECTIONS[:-1]:
        sec = data.get(sec_name) or {}
        if not isinstance(sec, dict):
            continue
        raw = _extract_numeric_score(sec, _SECTION_SCORE_KEYS.get(sec_name, ["评分"]))
        score = _normalize_score(raw) if raw > 0 else 0.0
        dim_key = _SECTION_DIM_KEYS.get(sec_name, sec_name)
        details_parts: list[str] = []
        for k, v in sec.items():
            if k.endswith("评分") or k == "评分":
                continue
            if isinstance(v, str) and v.strip():
                details_parts.append(f"{k}：{v.strip()[:120]}")
            elif isinstance(v, list) and v:
                details_parts.append(f"{k}：{'；'.join(str(x) for x in v[:3])}")
        details = " | ".join(details_parts[:4])[:400]
        passed = score >= 60 if score > 0 else True
        dims.append(
            DimensionScore(
                dimension=dim_key,
                score=score,
                max_score=100.0,
                details=details,
                passed=passed,
            )
        )

    suggestions: list[str] = []
    top_issue = str(conclusion.get("本章最大问题", "")).strip()
    priority = str(conclusion.get("最需要优先修改部分", "")).strip()
    if top_issue:
        suggestions.append(f"【最大问题】{top_issue}")
    if priority:
        suggestions.append(f"【优先修改】{priority}")

    for sec_name in _CONTINUITY_SECTIONS:
        sec = data.get(sec_name) or {}
        if isinstance(sec, dict):
            suggestions.extend(_collect_section_suggestions(sec, sec_name))

    rewrite = str(conclusion.get("是否建议重写", "")).strip()
    rewrite_note = str(conclusion.get("重写说明", "")).strip()
    summary_parts = []
    if top_issue:
        summary_parts.append(top_issue)
    if rewrite:
        summary_parts.append(f"改稿建议：{rewrite}")
    if rewrite_note:
        summary_parts.append(rewrite_note[:120])

    seen: set[str] = set()
    deduped: list[str] = []
    for s in suggestions:
        key = s.strip()
        if key and key not in seen:
            seen.add(key)
            deduped.append(key)

    continuity_sections = {
        k: data[k] for k in _CONTINUITY_SECTIONS if k in data and isinstance(data[k], dict)
    }

    return ReviewerVerdict(
        provider=spec["provider"],
        model=spec["model"],
        label=spec.get("label") or spec["provider"],
        ok=True,
        overall_score=overall,
        summary=" · ".join(summary_parts)[:500] if summary_parts else "连续性联合评审完成",
        dimensions=dims,
        suggestions=deduped[:12],
        continuity_sections=continuity_sections,
        top_issue=top_issue,
        rewrite_recommendation=rewrite,
    )


def _verdict_from_legacy_data(
    spec: dict[str, Any],
    data: dict[str, Any],
) -> ReviewerVerdict:
    dims = [
        DimensionScore(
            dimension=str(d.get("dimension", "unknown")),
            score=_normalize_score(float(d.get("score", 0))),
            max_score=100.0,
            details=str(d.get("details", "")),
            passed=bool(d.get("passed", True)),
        )
        for d in data.get("dimensions", [])
    ]
    suggestions = [str(s) for s in data.get("suggestions", []) if str(s).strip()]
    raw_overall = float(data.get("overall_score", 0))
    return ReviewerVerdict(
        provider=spec["provider"],
        model=spec["model"],
        label=spec.get("label") or spec["provider"],
        ok=True,
        overall_score=_normalize_score(raw_overall),
        summary=str(data.get("summary", "")),
        dimensions=dims,
        suggestions=suggestions,
    )


def _verdict_from_data(
    spec: dict[str, Any],
    data: dict[str, Any],
) -> ReviewerVerdict:
    if _is_continuity_format(data):
        return _verdict_from_continuity_data(spec, data)
    return _verdict_from_legacy_data(spec, data)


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
            max_tokens=4096,
            response_format={"type": "json_object"},
        )
        data = _parse_review_json(resp.content)
        return _verdict_from_data(spec, data)
    except Exception as e:
        logger.warning("Continuity peer review failed for %s: %s", label, e)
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
        raise ValueError("连续性联合评审已在设置中关闭，请在 AI 页开启")


def _format_character_states(char_states: list[dict[str, Any]]) -> str:
    lines: list[str] = []
    for cs in char_states[:15]:
        name = cs.get("name") or "未知"
        state = cs.get("state_json") or {}
        if isinstance(state, dict) and state:
            lines.append(f"- {name}：{json.dumps(state, ensure_ascii=False)[:350]}")
        elif state:
            lines.append(f"- {name}：{str(state)[:200]}")
    return "\n".join(lines) if lines else "（未记录人物状态；请结合上一章与大纲推断）"


def _format_foreshadowing(foreshadowings: list[dict[str, Any]]) -> str:
    if not foreshadowings:
        return "（暂无未回收伏笔记录）"
    lines = []
    for f in foreshadowings[:20]:
        desc = f.get("description") or ""
        imp = f.get("importance") or ""
        lines.append(f"- [{imp}] {desc}")
    return "\n".join(lines)


async def build_chapter_review_context(
    db: AsyncSession,
    chapter: Chapter,
    book: Book,
    text: str,
) -> dict[str, Any]:
    memory = MemoryService(db)
    ctx = await memory.build_context(chapter.book_id, chapter.id)
    critical = ctx.critical
    stage = resolve_stage_for_order(book, chapter.order_index)

    prev_r = await db.execute(
        select(Chapter)
        .where(
            Chapter.book_id == chapter.book_id,
            Chapter.order_index == chapter.order_index - 1,
        )
        .limit(1)
    )
    prev = prev_r.scalar_one_or_none()
    if prev and (prev.summary or "").strip():
        last_summary = prev.summary.strip()
    elif prev and prev.content:
        last_summary = (prev.content or "")[:400] + "…"
    else:
        last_summary = "（首章或上一章尚无摘要）"

    recent_r = await db.execute(
        select(Chapter)
        .where(
            Chapter.book_id == chapter.book_id,
            Chapter.order_index < chapter.order_index,
        )
        .order_by(Chapter.order_index.desc())
        .limit(10)
    )
    recent_chs = list(reversed(recent_r.scalars().all()))
    recent_lines = []
    for ch in recent_chs:
        snip = (ch.summary or "").strip() or (ch.content or "")[:180]
        if snip:
            recent_lines.append(f"第{ch.order_index}章《{ch.title or ''}》：{snip}")
    recent_story = "\n".join(recent_lines) if recent_lines else "（暂无近期章节摘要）"

    snap = chapter.outline_snapshot or {}
    events = snap.get("core_events") or []

    return {
        "book_title": book.title,
        "genre": book.genre,
        "logline": book.logline or "",
        "order_index": chapter.order_index,
        "chapter_title": chapter.title or f"第{chapter.order_index}章",
        "outline_events": events[:8],
        "chapter_text": text[:12000],
        "last_chapter_summary": last_summary[:2000],
        "recent_story_summary": recent_story[:4000],
        "stage_name": stage["stage_name"],
        "stage_position": stage["stage_position"],
        "current_stage_goal": stage["stage_goal"],
        "stage_milestones": stage.get("stage_milestones") or [],
        "character_state": _format_character_states(critical.get("character_states") or []),
        "world_rules": critical.get("world_setting") or "（未设定世界观）",
        "foreshadowing": _format_foreshadowing(critical.get("foreshadowings") or []),
        "history_review": "（暂无历史评审记录）",
    }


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


_DIM_LABEL_CN: dict[str, str] = {
    "plot_continuity": "剧情连贯",
    "character": "人物合理",
    "setting": "设定校验",
    "foreshadowing": "伏笔悬念",
    "pacing": "节奏爽点",
    "stage_goal": "阶段目标",
    "long_term": "长期风险",
    "overall": "综合",
}


def _format_reviewer_briefs(report: PeerReviewReport) -> list[dict[str, Any]]:
    briefs: list[dict[str, Any]] = []
    for r in report.reviews:
        dim_lines: list[str] = []
        for d in r.dimensions:
            label = _DIM_LABEL_CN.get(d.dimension, d.dimension)
            line = f"{label} {d.score:.0f}/100"
            if d.details:
                line += f"（{d.details[:100]}）"
            dim_lines.append(line)
        briefs.append(
            {
                "label": r.label or r.provider,
                "provider": r.provider,
                "ok": r.ok,
                "overall_score": f"{r.overall_score:.1f}" if r.ok else "",
                "summary": r.summary or "",
                "top_issue": r.top_issue or "",
                "rewrite_recommendation": r.rewrite_recommendation or "",
                "dimension_lines": dim_lines,
                "suggestions": list(r.suggestions[:10]),
            }
        )
    return briefs


def _strip_markdown_fence(text: str) -> str:
    t = (text or "").strip()
    if t.startswith("```"):
        t = re.sub(r"^```\w*\n?", "", t)
        t = re.sub(r"\n?```$", "", t)
    return t.strip()


async def synthesize_creator_interpretation(
    db: AsyncSession,
    chapter: Chapter,
    report: PeerReviewReport,
    *,
    content: str | None = None,
    router: ModelRouter | None = None,
) -> CreatorInterpretationOut:
    """主创作模型消化各评审意见，生成可编辑的主创理解。"""
    router = router or get_model_router()
    _ensure_peer_review_enabled()

    if not any(r.ok for r in report.reviews):
        raise ValueError("评审均未成功，无法生成主创理解")

    book_r = await db.execute(select(Book).where(Book.id == chapter.book_id))
    book = book_r.scalar_one_or_none()
    if not book:
        raise ValueError("Book not found")

    text = (content if content is not None else chapter.content or "").strip()
    excerpt = text[:3500] if text else ""

    prompt = render_template(
        PromptTemplate.CHAPTER_PEER_REVIEW_SYNTHESIZE,
        book_title=book.title,
        order_index=chapter.order_index,
        chapter_title=chapter.title or f"第{chapter.order_index}章",
        chapter_excerpt=excerpt,
        consensus_score=f"{report.consensus_score:.1f}",
        merged_suggestions=report.merged_suggestions,
        reviewer_briefs=_format_reviewer_briefs(report),
    )

    resp = await router.complete(
        TaskType.CHAPTER_GENERATE,
        [{"role": "user", "content": prompt}],
        temperature=0.45,
        max_tokens=2048,
    )
    interpretation = _strip_markdown_fence(resp.content)
    if not interpretation:
        raise ValueError("主创作模型未返回有效理解文本")

    return CreatorInterpretationOut(
        interpretation=interpretation,
        provider=resp.provider,
        model=resp.model,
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

    ctx = await build_chapter_review_context(db, chapter, book, text)
    prompt = render_template(PromptTemplate.CHAPTER_PEER_REVIEW, **ctx)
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
