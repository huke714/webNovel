from __future__ import annotations

import re
import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Book, Chapter
from app.services.generation_state import merge_generation_meta, now_iso
from app.services.novel_rule_engine import (
    RULE_ENGINE_VERSION,
    build_chapter_card,
    format_rule_prompt_block,
    get_novel_config,
)
from app.services.pace_engine import evaluate_pace_with_metrics, has_blocking_issue
from app.services.router_factory import get_model_router
from app.services.text_escape import escape_fstring
from webnovel_model_router import ModelRouter
from webnovel_prompts import PromptTemplate, render_template
from webnovel_shared.constants import TaskType
from webnovel_shared.schemas import PaceIssue, PaceMetrics


class PaceService:
    def __init__(self, db: AsyncSession, router: ModelRouter | None = None):
        self.db = db
        self.router = router or get_model_router()

    async def check(
        self,
        book_id: uuid.UUID,
        chapter_id: uuid.UUID,
        chapter_text: str,
        *,
        slow_brake: bool = False,
    ) -> tuple[list[PaceIssue], PaceMetrics]:
        book, chapter = await self._load_book_chapter(book_id, chapter_id)
        config = get_novel_config(book)
        card = build_chapter_card(book, chapter, chapter.outline_snapshot or {}, config=config)
        return evaluate_pace_with_metrics(
            chapter_text,
            config=config,
            chapter_card=card,
            slow_brake=slow_brake,
        )

    async def check_and_persist(
        self,
        chapter: Chapter,
        book_id: uuid.UUID,
        chapter_id: uuid.UUID,
        chapter_text: str,
        *,
        slow_brake: bool = False,
        pace_auto_fixed: bool | None = None,
        repair_attempts: int | None = None,
    ) -> tuple[list[PaceIssue], PaceMetrics]:
        issues, metrics = await self.check(
            book_id,
            chapter_id,
            chapter_text,
            slow_brake=slow_brake,
        )
        checked_at = now_iso()
        chapter.generation_meta = merge_generation_meta(
            chapter.generation_meta,
            pace_issues=[i.model_dump() for i in issues],
            pace_metrics=metrics.model_dump(),
            pace_passed=not has_blocking_issue(issues),
            pace_auto_fixed=pace_auto_fixed,
            pace_checked_at=checked_at,
            pace_repair_attempts=repair_attempts,
            rule_engine_version=RULE_ENGINE_VERSION,
        )
        return issues, metrics

    async def fix(
        self,
        book_id: uuid.UUID,
        chapter_id: uuid.UUID,
        chapter_text: str,
        issues: list[PaceIssue],
        metrics: PaceMetrics,
    ) -> str:
        if not issues or not (chapter_text or "").strip():
            return chapter_text
        book, chapter = await self._load_book_chapter(book_id, chapter_id)
        config = get_novel_config(book)
        card = build_chapter_card(book, chapter, chapter.outline_snapshot or {}, config=config)
        issue_lines = "\n".join(
            f"- [{i.severity}] {i.category}: {escape_fstring(i.message)}"
            + (f"；建议：{escape_fstring(i.suggestion)}" if i.suggestion else "")
            + (f"；片段：{escape_fstring(i.span_hint)}" if i.span_hint else "")
            for i in issues
        )
        prompt = render_template(
            PromptTemplate.PACE_FIX,
            rule_prompt_block=format_rule_prompt_block(config, card),
            issues_list=issue_lines,
            metrics=metrics,
            chapter_text=chapter_text,
        )
        resp = await self.router.complete(
            TaskType.POLISH_L2,
            [
                {"role": "system", "content": "你是网文节奏责编，只输出修订后的正文纯文本，不要 JSON 或解释。"},
                {"role": "user", "content": prompt},
            ],
            temperature=0.35,
            max_tokens=8192,
        )
        fixed = (resp.content or "").strip()
        if fixed.startswith("```"):
            fixed = re.sub(r"^```\w*\n?", "", fixed)
            fixed = re.sub(r"\n?```$", "", fixed).strip()
        if not fixed:
            raise RuntimeError("AI 未返回有效节奏修订正文")
        return fixed

    async def check_fix_and_persist(
        self,
        chapter: Chapter,
        book_id: uuid.UUID,
        chapter_id: uuid.UUID,
        chapter_text: str,
        *,
        slow_brake: bool = False,
        auto_fix_blocking: bool = True,
        max_attempts: int = 1,
    ) -> tuple[str, list[PaceIssue], PaceMetrics, bool, int]:
        issues, metrics = await self.check_and_persist(
            chapter,
            book_id,
            chapter_id,
            chapter_text,
            slow_brake=slow_brake,
            pace_auto_fixed=False,
            repair_attempts=0,
        )
        text = chapter_text
        attempts = 0
        auto_fixed = False
        while auto_fix_blocking and has_blocking_issue(issues) and attempts < max_attempts:
            attempts += 1
            fixed = await self.fix(book_id, chapter_id, text, issues, metrics)
            if fixed == text:
                break
            auto_fixed = True
            text = fixed
            chapter.content = fixed
            issues, metrics = await self.check_and_persist(
                chapter,
                book_id,
                chapter_id,
                text,
                slow_brake=slow_brake,
                pace_auto_fixed=True,
                repair_attempts=attempts,
            )
        if not auto_fixed:
            chapter.generation_meta = merge_generation_meta(
                chapter.generation_meta,
                pace_auto_fixed=False,
                pace_repair_attempts=attempts,
            )
        return text, issues, metrics, auto_fixed, attempts

    async def _load_book_chapter(self, book_id: uuid.UUID, chapter_id: uuid.UUID) -> tuple[Book, Chapter]:
        book_r = await self.db.execute(select(Book).where(Book.id == book_id))
        book = book_r.scalar_one()
        chapter_r = await self.db.execute(select(Chapter).where(Chapter.id == chapter_id))
        chapter = chapter_r.scalar_one()
        return book, chapter
