"""章节连贯性校验与自动修订."""

from __future__ import annotations

import json
import re
import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from webnovel_prompts import PromptTemplate, render_template
from webnovel_shared.constants import TaskType
from webnovel_shared.schemas import ConsistencyIssue
from webnovel_model_router import ModelRouter

from app.services.text_escape import escape_fstring
from app.models import Chapter
from app.services.generation_state import merge_generation_meta, now_iso
from app.services.memory import MemoryService
from app.services.router_factory import get_model_router


class ConsistencyService:
    def __init__(self, db: AsyncSession, router: ModelRouter | None = None):
        self.db = db
        self.router = router or get_model_router()
        self.memory = MemoryService(db)

    async def check(
        self,
        book_id: uuid.UUID,
        chapter_id: uuid.UUID,
        chapter_text: str,
    ) -> list[ConsistencyIssue]:
        if not (chapter_text or "").strip():
            return []
        ctx = await self.memory.build_context(book_id, chapter_id)
        critical = ctx.critical
        prompt = render_template(
            PromptTemplate.CONSISTENCY_CHECK,
            world_setting=critical.get("world_setting", ""),
            character_states=critical.get("character_states", []),
            character_roster=critical.get("character_roster", []),
            protagonist_name=critical.get("protagonist_name", ""),
            recent_scene_beats=critical.get("recent_scene_beats", []),
            active_foreshadowing=critical.get("foreshadowings", []),
            recent_summaries=ctx.short_term,
            chapter_text=chapter_text,
        )
        try:
            resp = await self.router.complete(
                TaskType.CONSISTENCY_CHECK,
                [{"role": "user", "content": prompt}],
                temperature=0.2,
                response_format={"type": "json_object"},
            )
            return _parse_issues(resp.content)
        except Exception:
            return []

    async def check_and_persist(
        self,
        chapter: Chapter,
        book_id: uuid.UUID,
        chapter_id: uuid.UUID,
        chapter_text: str,
    ) -> list[ConsistencyIssue]:
        issues = await self.check(book_id, chapter_id, chapter_text)
        checked_at = now_iso()
        chapter.generation_meta = merge_generation_meta(
            chapter.generation_meta,
            consistency_issues=[i.model_dump() for i in issues],
            consistency_checked_at=checked_at,
        )
        return issues

    async def fix(
        self,
        book_id: uuid.UUID,
        chapter_id: uuid.UUID,
        chapter_text: str,
        issues: list[ConsistencyIssue],
    ) -> str:
        if not issues or not chapter_text.strip():
            return chapter_text
        ctx = await self.memory.build_context(book_id, chapter_id)
        critical = ctx.critical
        issues_lines = "\n".join(
            f"- [{i.severity}] {i.category}: {escape_fstring(i.message)}"
            + (f"（片段：{escape_fstring(i.span_hint)}）" if i.span_hint else "")
            for i in issues
        )
        prompt = render_template(
            PromptTemplate.CONSISTENCY_FIX,
            world_setting=critical.get("world_setting", ""),
            character_states=critical.get("character_states", []),
            character_roster=critical.get("character_roster", []),
            protagonist_name=critical.get("protagonist_name", ""),
            recent_scene_beats=critical.get("recent_scene_beats", []),
            recent_summaries=ctx.short_term,
            issues_list=issues_lines,
            chapter_text=chapter_text,
        )
        try:
            resp = await self.router.complete(
                TaskType.POLISH_L2,
                [
                    {"role": "system", "content": "你是网文责编，只输出修订后的正文纯文本，不要 JSON 或解释。"},
                    {"role": "user", "content": prompt},
                ],
                temperature=0.4,
                max_tokens=8192,
            )
        except Exception as e:
            raise RuntimeError(f"AI 修订调用失败：{e}") from e
        fixed = (resp.content or "").strip()
        if fixed.startswith("```"):
            fixed = re.sub(r"^```\w*\n?", "", fixed)
            fixed = re.sub(r"\n?```$", "", fixed).strip()
        if not fixed:
            raise RuntimeError("AI 未返回有效修订正文")
        return fixed

    async def check_fix_and_persist(
        self,
        chapter: Chapter,
        book_id: uuid.UUID,
        chapter_id: uuid.UUID,
        chapter_text: str,
        *,
        auto_fix_blocking: bool = True,
    ) -> tuple[str, list[ConsistencyIssue], bool]:
        """校验；存在 block 级问题时尝试自动修订并再次校验。"""
        issues = await self.check_and_persist(chapter, book_id, chapter_id, chapter_text)
        text = chapter_text
        auto_fixed = False
        if auto_fix_blocking and _should_auto_fix(issues):
            text = await self.fix(book_id, chapter_id, text, issues)
            if text != chapter_text:
                auto_fixed = True
                chapter.content = text
                issues = await self.check_and_persist(chapter, book_id, chapter_id, text)
        return text, issues, auto_fixed


_CRITICAL_CATEGORIES = frozenset(
    {"name_confusion", "relation_confusion", "scene_repeat", "character", "relation", "name"}
)


def _has_blocking(issues: list[ConsistencyIssue]) -> bool:
    return any(i.severity == "block" for i in issues)


def _should_auto_fix(issues: list[ConsistencyIssue]) -> bool:
    if _has_blocking(issues):
        return True
    return any(i.category in _CRITICAL_CATEGORIES for i in issues)


def _parse_issues(content: str) -> list[ConsistencyIssue]:
    data = _parse_json(content)
    if isinstance(data, list):
        items = data
    else:
        items = data.get("issues", []) if isinstance(data, dict) else []
    out: list[ConsistencyIssue] = []
    for raw in items:
        if not isinstance(raw, dict):
            continue
        try:
            out.append(ConsistencyIssue(**raw))
        except Exception:
            msg = raw.get("message") or str(raw)
            out.append(
                ConsistencyIssue(
                    severity=raw.get("severity", "warn"),
                    category=raw.get("category", "logic"),
                    message=msg,
                    span_hint=raw.get("span_hint", ""),
                )
            )
    return out


def _parse_json(text: str) -> Any:
    text = text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```\w*\n?", "", text)
        text = re.sub(r"\n?```$", "", text)
    return json.loads(text)
