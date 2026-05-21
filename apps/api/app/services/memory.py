"""MemorySvc: critical + short-term + long-term + few-shot context."""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models import (
    Book,
    Chapter,
    Character,
    CharacterState,
    ExampleFragment,
    Foreshadowing,
    StyleProfile,
    WorldSetting,
)
from app.services.character_roster import build_recent_openings, build_scene_beats, format_character_roster
from app.services.novel_rule_engine import get_novel_config
from app.services.text_escape import escape_fstring
from app.vector_store import get_vector_store
from webnovel_shared.schemas import MemoryContextOut


class MemoryService:
    SHORT_TERM_CHAPTERS = 5
    LONG_TERM_TOP_K = 5

    def __init__(self, db: AsyncSession):
        self.db = db
        self.vector = get_vector_store()

    async def build_context(
        self,
        book_id: uuid.UUID,
        chapter_id: uuid.UUID,
    ) -> MemoryContextOut:
        chapter = await self._get_chapter(chapter_id)
        outline = chapter.outline_snapshot or {}
        query_text = " ".join(outline.get("core_events", [])) or chapter.title or chapter.summary

        critical = await self._build_critical(book_id, chapter.order_index)
        short_term = await self._build_short_term(book_id, chapter.order_index)
        long_term = await self.vector.query_async(
            "chapter_summaries",
            query_text,
            book_id=str(book_id),
            top_k=self.LONG_TERM_TOP_K,
        )
        few_shot = await self._build_few_shot(book_id, outline)

        return MemoryContextOut(
            critical=critical,
            short_term=short_term,
            long_term=long_term,
            few_shot=few_shot,
        )

    async def _get_chapter(self, chapter_id: uuid.UUID) -> Chapter:
        result = await self.db.execute(select(Chapter).where(Chapter.id == chapter_id))
        ch = result.scalar_one()
        return ch

    async def _build_critical(self, book_id: uuid.UUID, current_order: int = 0) -> dict[str, Any]:
        fs_result = await self.db.execute(
            select(Foreshadowing).where(
                Foreshadowing.book_id == book_id,
                Foreshadowing.status == "open",
            )
        )
        foreshadowings = [
            {
                "id": str(f.id),
                "description": f.description,
                "importance": f.importance,
            }
            for f in fs_result.scalars().all()
        ]

        char_result = await self.db.execute(
            select(Character).where(Character.book_id == book_id)
        )
        characters = char_result.scalars().all()
        char_states = []
        for c in characters:
            st = await self.db.execute(
                select(CharacterState)
                .join(Chapter, Chapter.id == CharacterState.chapter_id)
                .where(CharacterState.character_id == c.id)
                .order_by(Chapter.order_index.desc(), Chapter.updated_at.desc(), CharacterState.id.desc())
                .limit(1)
            )
            latest = st.scalar_one_or_none()
            char_states.append(
                {
                    "character_id": str(c.id),
                    "name": c.name,
                    "state_json": latest.state_data if latest else {},
                }
            )

        style_result = await self.db.execute(
            select(StyleProfile).where(StyleProfile.book_id == book_id)
        )
        style = style_result.scalar_one_or_none()

        world_result = await self.db.execute(
            select(WorldSetting).where(WorldSetting.book_id == book_id)
        )
        world = world_result.scalar_one_or_none()

        book_result = await self.db.execute(select(Book).where(Book.id == book_id))
        book = book_result.scalar_one_or_none()
        roster = format_character_roster(list(characters), book)
        protagonist_name = (book.metadata_ or {}).get("protagonist_name", "") if book else ""
        if not protagonist_name and roster:
            protagonist_name = next((r["name"] for r in roster if r.get("is_protagonist")), roster[0]["name"])

        return {
            "foreshadowings": foreshadowings,
            "character_states": char_states,
            "character_roster": roster,
            "protagonist_name": protagonist_name,
            "recent_scene_beats": await build_scene_beats(self.db, book_id, current_order),
            "recent_opening_excerpts": await build_recent_openings(self.db, book_id, current_order),
            "style_constraints": style.constraints if style else {},
            "world_setting": _format_world(world),
            "novel_config": get_novel_config(book).model_dump() if book else {},
        }

    async def _build_short_term(self, book_id: uuid.UUID, current_order: int) -> list[str]:
        result = await self.db.execute(
            select(Chapter)
            .where(Chapter.book_id == book_id, Chapter.order_index < current_order)
            .order_by(Chapter.order_index.desc())
            .limit(self.SHORT_TERM_CHAPTERS)
        )
        chapters = list(reversed(result.scalars().all()))
        return [
            f"第{ch.order_index}章《{escape_fstring(ch.title)}》："
            f"{escape_fstring(ch.summary or (ch.content or '')[:200])}"
            for ch in chapters
            if ch.summary or ch.content
        ]

    async def _build_few_shot(self, book_id: uuid.UUID, outline: dict) -> list[dict]:
        shuangdian = outline.get("shuangdian_type", "")
        tags = [shuangdian] if shuangdian else []
        q = select(ExampleFragment).limit(2)
        if tags:
            pass  # simple: fetch book-specific or global examples
        result = await self.db.execute(
            select(ExampleFragment)
            .where((ExampleFragment.book_id == book_id) | (ExampleFragment.book_id.is_(None)))
            .limit(2)
        )
        fragments = result.scalars().all()
        if not fragments:
            vec_hits = await self.vector.query_async("example_fragments", shuangdian or "爽点", top_k=2)
            return [{"content": h["text"], "scene_tags": [], "technique_annotation": ""} for h in vec_hits]
        return [
            {
                "content": f.content,
                "scene_tags": f.scene_tags,
                "technique_annotation": f.technique_annotation,
            }
            for f in fragments
        ]

    async def update_after_generation(
        self,
        book_id: uuid.UUID,
        chapter_id: uuid.UUID,
        summary: str,
        new_foreshadowing: list[dict],
        resolved_ids: list[str],
        character_updates: list[dict],
    ) -> None:
        ch = await self._get_chapter(chapter_id)
        ch.summary = summary
        await self.vector.upsert_chapter_summary_async(
            str(chapter_id),
            str(book_id),
            summary,
            str(ch.volume_id) if ch.volume_id else None,
        )

        for nf in new_foreshadowing:
            fs = Foreshadowing(
                book_id=book_id,
                description=nf.get("desc", ""),
                importance=nf.get("importance", "medium"),
                status="open",
                planted_chapter_id=chapter_id,
            )
            self.db.add(fs)

        for rid in resolved_ids:
            try:
                fid = uuid.UUID(rid)
            except ValueError:
                continue
            result = await self.db.execute(select(Foreshadowing).where(Foreshadowing.id == fid))
            fs = result.scalar_one_or_none()
            if fs:
                fs.status = "resolved"
                fs.resolved_chapter_id = chapter_id

        for upd in character_updates:
            try:
                cid = uuid.UUID(str(upd.get("character_id")))
            except (ValueError, TypeError):
                continue
            exists = await self.db.execute(
                select(Character.id).where(Character.book_id == book_id, Character.id == cid)
            )
            if not exists.scalar_one_or_none():
                continue
            self.db.add(
                CharacterState(
                    character_id=cid,
                    chapter_id=chapter_id,
                    state_data=upd.get("changes", {}),
                )
            )


def _format_world(world: WorldSetting | None) -> str:
    if not world:
        return "（未设定世界观）"
    return (
        f"时代：{world.era_background}\n"
        f"力量体系：{world.power_system}\n"
        f"势力：{world.factions}\n"
        f"规则：{world.key_rules}"
    )
