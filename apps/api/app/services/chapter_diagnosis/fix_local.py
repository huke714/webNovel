"""Localized span repair with diff preview (no full-chapter rewrite)."""

from __future__ import annotations

import json
import re
import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Book, Chapter
from app.services.novel_rule_engine import build_chapter_card, get_novel_config
from app.services.router_factory import get_model_router
from app.services.text_escape import escape_fstring
from webnovel_model_router import ModelRouter
from webnovel_prompts import PromptTemplate, render_template
from webnovel_shared.constants import TaskType
from webnovel_shared.schemas import DiagnosisFixPreviewOut, DiagnosisIssue


def locate_span(text: str, span_hint: str, *, window: int = 400) -> tuple[int, int, str]:
    plain = text or ""
    hint = (span_hint or "").strip()
    if hint and hint in plain:
        start = plain.index(hint)
        end = start + len(hint)
        return start, end, plain[start:end]
    if len(plain) <= window * 2:
        return 0, len(plain), plain
    if hint:
        idx = plain.find(hint[: min(40, len(hint))])
        if idx >= 0:
            start = max(0, idx - 80)
            end = min(len(plain), idx + len(hint) + 120)
            return start, end, plain[start:end]
    return max(0, len(plain) - window), len(plain), plain[max(0, len(plain) - window) :]


def apply_span_patch(text: str, start: int, end: int, replacement: str) -> str:
    return plain[:start] + replacement + plain[end:] if (plain := text) else replacement


class LocalFixService:
    def __init__(self, db: AsyncSession, router: ModelRouter | None = None):
        self.db = db
        self.router = router or get_model_router()

    async def preview(
        self,
        book_id: uuid.UUID,
        chapter_id: uuid.UUID,
        chapter_text: str,
        issue: DiagnosisIssue,
    ) -> DiagnosisFixPreviewOut:
        book, chapter = await self._load(book_id, chapter_id)
        config = get_novel_config(book)
        card = build_chapter_card(book, chapter, chapter.outline_snapshot or {}, config=config)
        start, end, target = locate_span(chapter_text, issue.span_hint)
        ctx_before = chapter_text[max(0, start - 300) : start]
        ctx_after = chapter_text[end : end + 300]
        prompt = render_template(
            PromptTemplate.DIAGNOSIS_FIX_LOCAL,
            novel_type=config.novel_type,
            platform=config.platform,
            style=config.style,
            core_event=card.core_event,
            conflict=card.conflict,
            hook=card.hook,
            rule_id=escape_fstring(issue.rule_id),
            message=escape_fstring(issue.message),
            suggestion=escape_fstring(issue.suggestion or ""),
            context_before=ctx_before,
            target_span=target,
            context_after=ctx_after,
        )
        resp = await self.router.complete(
            TaskType.POLISH_L2,
            [
                {
                    "role": "system",
                    "content": "只输出 JSON，replacement_text 仅包含待修区间替换内容。",
                },
                {"role": "user", "content": prompt},
            ],
            temperature=0.35,
            response_format={"type": "json_object"},
        )
        data = _parse_json(resp.content or "{}")
        replacement = str(data.get("replacement_text") or "").strip()
        if not replacement:
            raise RuntimeError("AI 未返回有效局部修订")
        chapter_after = apply_span_patch(chapter_text, start, end, replacement)
        return DiagnosisFixPreviewOut(
            chapter_id=chapter_id,
            issue_id=issue.id,
            rule_id=issue.rule_id,
            original_span=target,
            proposed_span=replacement,
            change_summary=str(data.get("change_summary") or ""),
            chapter_before=chapter_text,
            chapter_after=chapter_after,
            span_start=start,
            span_end=end,
        )

    async def apply_preview(
        self,
        chapter: Chapter,
        preview: DiagnosisFixPreviewOut,
        *,
        use_proposed: bool = True,
    ) -> str:
        text = preview.chapter_after if use_proposed else preview.chapter_before
        chapter.content = text
        return text

    async def _load(self, book_id: uuid.UUID, chapter_id: uuid.UUID) -> tuple[Book, Chapter]:
        book_r = await self.db.execute(select(Book).where(Book.id == book_id))
        book = book_r.scalar_one()
        ch_r = await self.db.execute(select(Chapter).where(Chapter.id == chapter_id))
        return book, ch_r.scalar_one()


def _parse_json(text: str) -> dict:
    text = text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```\w*\n?", "", text)
        text = re.sub(r"\n?```$", "", text)
    return json.loads(text)
