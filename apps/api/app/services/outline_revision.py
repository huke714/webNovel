"""Outline revision flow extracted from outline_generate."""

from __future__ import annotations

import uuid
from typing import TYPE_CHECKING

from app.services.outline_digest import (
    chapter_has_prose,
    format_compact_outline_digest,
)
from app.services.outline_foreshadowing import (
    merge_tail_foreshadowings,
    replace_book_foreshadowings,
)
from app.services.outline_parsing import flatten_chapters

TAIL_REVISE_BATCH_SIZE = 10

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession

    from app.models import Book, Chapter, Volume, WorldSetting
    from webnovel_model_router import ModelRouter


def resolve_revise_from_order(
    chapters: list[Chapter],
    *,
    from_order_index: int | None = None,
    auto_from_after_written: bool = False,
) -> int:
    """Return the first chapter order index included in revision."""
    if not chapters:
        raise ValueError("暂无章节")
    max_order = max(c.order_index for c in chapters)
    if auto_from_after_written:
        written = [c.order_index for c in chapters if chapter_has_prose(c)]
        if not written:
            raise ValueError(
                "尚无章节正文，无法自动确定后续修订起点。"
                "请先在写作页撰写部分章节，或手动指定「从第 N 章起」。"
            )
        start = max(written) + 1
        if start > max_order:
            raise ValueError(
                "按正文判断，全书已无后续章节可修订。"
                "请手动指定「从第 N 章起」或使用全书修正。"
            )
        return start
    if from_order_index is not None:
        if from_order_index < 1 or from_order_index > max_order:
            raise ValueError(f"起始章节须在 1–{max_order} 之间")
        return from_order_index
    return 1


async def apply_outline_revision_in_place(
    db: AsyncSession,
    book_id: uuid.UUID,
    chapters: list[Chapter],
    data: dict,
    names: list[str],
    protagonist: str,
    *,
    from_order_index: int = 1,
    through_order_index: int | None = None,
) -> int:
    """Patch chapter outlines in-place for the requested tail range."""
    from sqlalchemy import select

    from app.models import Book, Volume
    from app.services.novel_rule_engine import enrich_outline_with_chapter_card, get_novel_config
    from app.services.outline_chapter_sanitize import sanitize_chapter_outline

    book_r = await db.execute(select(Book).where(Book.id == book_id))
    book = book_r.scalar_one()
    novel_config = get_novel_config(book)
    sorted_chs = sorted(chapters, key=lambda c: c.order_index)
    if through_order_index is not None:
        tail_chs = [
            c
            for c in sorted_chs
            if from_order_index <= c.order_index <= through_order_index
        ]
    else:
        tail_chs = [c for c in sorted_chs if c.order_index >= from_order_index]
    if not tail_chs:
        raise ValueError("没有可修订的后续章节")

    raw_chapters = data.get("chapters")
    if isinstance(raw_chapters, list) and raw_chapters:
        new_defs = [c for c in raw_chapters if isinstance(c, dict)]
    else:
        new_defs = flatten_chapters(data)

    if len(new_defs) != len(tail_chs):
        if through_order_index is not None and through_order_index > from_order_index:
            range_hint = f"第 {from_order_index}–{through_order_index} 章"
        else:
            range_hint = f"第 {from_order_index} 章起"
        raise ValueError(
            f"修订后章节数为 {len(new_defs)}，应为 {len(tail_chs)} 章（{range_hint}）。"
            "请调整意见后重试。"
        )
    for ch, ch_data in zip(tail_chs, new_defs):
        clean = sanitize_chapter_outline(ch_data, names, protagonist)
        ch.title = clean["title"] or f"第{ch.order_index}章"
        ch.outline_snapshot = enrich_outline_with_chapter_card(
            book,
            ch,
            {
                "core_events": clean["core_events"],
                "shuangdian_type": clean["shuangdian_type"],
                "emotion_curve": clean["emotion_curve"],
                "target_words": clean["target_words"],
                "conflict": clean["conflict"],
                "gain": clean["gain"],
                "hook": clean["hook"],
                "forbidden": clean["forbidden"],
                "rule_tags": clean["rule_tags"],
            },
            config=novel_config,
        )
    if from_order_index <= 1:
        vol_payload = data.get("volumes")
        if isinstance(vol_payload, list) and vol_payload:
            vol_r = await db.execute(
                select(Volume).where(Volume.book_id == book_id).order_by(Volume.order_index)
            )
            existing_vols = list(vol_r.scalars().all())
            for i, vd in enumerate(vol_payload):
                if not isinstance(vd, dict) or i >= len(existing_vols):
                    break
                title = str(vd.get("title") or "").strip()
                if title:
                    existing_vols[i].title = title
    await db.flush()
    return len(tail_chs)


def _build_tail_revise_prompt(
    book: Book,
    *,
    world: WorldSetting | None,
    roster: list[dict],
    protagonist: str,
    written_digest: str,
    logic_text: str,
    user_feedback: str,
    from_order: int,
    through_order: int,
    locked_chapters: list[Chapter],
    tail_batch: list[Chapter],
    volumes: list[Volume],
    refresh_foreshadowings: bool,
) -> str:
    from webnovel_prompts import PromptTemplate, render_template

    batch_from = tail_batch[0].order_index
    batch_through = tail_batch[-1].order_index
    return render_template(
        PromptTemplate.OUTLINE_REVISE_TAIL,
        title=book.title,
        genre=book.genre,
        logline=book.logline,
        world_setting=world.era_background if world else "（未设定）",
        protagonist_name=protagonist,
        character_roster=roster,
        written_digest=written_digest[:4000] if written_digest else "",
        narrative_logic_text=logic_text,
        user_feedback=user_feedback,
        from_order=batch_from,
        through_order=batch_through,
        locked_count=len(locked_chapters),
        locked_through=from_order - 1 if from_order > 1 else 0,
        tail_count=len(tail_batch),
        locked_outline_digest=format_compact_outline_digest(locked_chapters, volumes, max_chapters=20),
        tail_outline_digest=format_compact_outline_digest(tail_batch, volumes),
        refresh_foreshadowings=refresh_foreshadowings,
    )


async def _revise_outline_tail_batched(
    db: AsyncSession,
    router: ModelRouter,
    book: Book,
    book_id: uuid.UUID,
    chapters: list[Chapter],
    volumes: list[Volume],
    *,
    locked: list[Chapter],
    tail: list[Chapter],
    from_order: int,
    names: list[str],
    protagonist: str,
    world: WorldSetting | None,
    roster: list[dict],
    written_digest: str,
    logic_text: str,
    user_feedback: str,
    refresh_foreshadowings: bool,
) -> int:
    """Batch tail revisions to reduce truncation risks on long outputs."""
    from app.services.outline_llm import call_outline_llm

    total_revised = 0
    batches = [
        tail[i : i + TAIL_REVISE_BATCH_SIZE] for i in range(0, len(tail), TAIL_REVISE_BATCH_SIZE)
    ]
    for bi, batch in enumerate(batches):
        is_last = bi == len(batches) - 1
        context_locked = locked + tail[: bi * TAIL_REVISE_BATCH_SIZE]
        prompt = _build_tail_revise_prompt(
            book,
            world=world,
            roster=roster,
            protagonist=protagonist,
            written_digest=written_digest,
            logic_text=logic_text,
            user_feedback=user_feedback,
            from_order=from_order,
            through_order=max(c.order_index for c in chapters),
            locked_chapters=context_locked,
            tail_batch=batch,
            volumes=volumes,
            refresh_foreshadowings=refresh_foreshadowings and is_last,
        )
        data = await call_outline_llm(
            router,
            prompt,
            temperature=0.35,
            expected_chapters=len(batch),
        )
        total_revised += await apply_outline_revision_in_place(
            db,
            book_id,
            chapters,
            data,
            names,
            protagonist,
            from_order_index=batch[0].order_index,
            through_order_index=batch[-1].order_index,
        )
        if refresh_foreshadowings and is_last:
            await merge_tail_foreshadowings(db, book_id, data, from_order)
    return total_revised


async def revise_outline_for_book(
    db: AsyncSession,
    book_id: uuid.UUID,
    user_id: uuid.UUID,
    user_feedback: str,
    *,
    refresh_foreshadowings: bool = True,
    from_order_index: int | None = None,
    auto_from_after_written: bool = False,
) -> tuple[int, int, int, int]:
    """Revise outline. Return (chapter_count, revised_count, fs_count, from_order)."""
    from sqlalchemy import select

    from app.models import Book, Chapter, Character, Foreshadowing, Volume, WorldSetting
    from app.services.character_roster import (
        build_written_chapters_digest,
        ensure_story_cast,
        format_character_roster,
        get_protagonist_name,
    )
    from app.services.narrative_logic import ensure_narrative_logic, format_narrative_logic_text
    from app.services.outline_llm import call_outline_llm
    from app.services.router_factory import get_model_router
    from webnovel_prompts import PromptTemplate, render_template

    feedback = (user_feedback or "").strip()
    if not feedback:
        raise ValueError("请填写大纲修改意见")

    book_r = await db.execute(select(Book).where(Book.id == book_id, Book.user_id == user_id))
    book = book_r.scalar_one_or_none()
    if not book:
        raise ValueError("Book not found")

    ch_r = await db.execute(
        select(Chapter).where(Chapter.book_id == book_id).order_by(Chapter.order_index)
    )
    chapters = list(ch_r.scalars().all())
    if not chapters:
        raise ValueError("暂无章节大纲，请先生成全书大纲")

    vol_r = await db.execute(
        select(Volume).where(Volume.book_id == book_id).order_by(Volume.order_index)
    )
    volumes = list(vol_r.scalars().all())

    await ensure_story_cast(db, book_id)
    world_r = await db.execute(select(WorldSetting).where(WorldSetting.book_id == book_id))
    world = world_r.scalar_one_or_none()
    char_r = await db.execute(select(Character).where(Character.book_id == book_id))
    chars = list(char_r.scalars().all())
    roster = format_character_roster(chars, book)
    protagonist = get_protagonist_name(book, chars)
    names = [c.name for c in chars if c.name]
    written_digest = await build_written_chapters_digest(db, book_id)
    logic = await ensure_narrative_logic(db, book)
    logic_text = format_narrative_logic_text(logic)

    from_order = resolve_revise_from_order(
        chapters,
        from_order_index=from_order_index,
        auto_from_after_written=auto_from_after_written,
    )
    max_order = max(c.order_index for c in chapters)
    sorted_chs = sorted(chapters, key=lambda c: c.order_index)
    locked = [c for c in sorted_chs if c.order_index < from_order]
    tail = [c for c in sorted_chs if c.order_index >= from_order]

    router = get_model_router()
    fs_count = 0
    if from_order > 1 and len(tail) > TAIL_REVISE_BATCH_SIZE:
        revised_count = await _revise_outline_tail_batched(
            db,
            router,
            book,
            book_id,
            chapters,
            volumes,
            locked=locked,
            tail=tail,
            from_order=from_order,
            names=names,
            protagonist=protagonist,
            world=world,
            roster=roster,
            written_digest=written_digest,
            logic_text=logic_text,
            user_feedback=feedback,
            refresh_foreshadowings=refresh_foreshadowings,
        )
        if refresh_foreshadowings:
            fs_r = await db.execute(
                select(Foreshadowing).where(Foreshadowing.book_id == book_id)
            )
            fs_count = len(list(fs_r.scalars().all()))
    else:
        if from_order <= 1:
            prompt = render_template(
                PromptTemplate.OUTLINE_REVISE,
                title=book.title,
                genre=book.genre,
                logline=book.logline,
                world_setting=world.era_background if world else "（未设定）",
                protagonist_name=protagonist,
                character_roster=roster,
                written_digest=written_digest[:6000] if written_digest else "",
                narrative_logic_text=logic_text,
                user_feedback=feedback,
                chapter_count=len(chapters),
                current_outline_digest=format_compact_outline_digest(chapters, volumes, max_chapters=40),
                refresh_foreshadowings=refresh_foreshadowings,
            )
            expected = len(chapters)
        else:
            prompt = _build_tail_revise_prompt(
                book,
                world=world,
                roster=roster,
                protagonist=protagonist,
                written_digest=written_digest,
                logic_text=logic_text,
                user_feedback=feedback,
                from_order=from_order,
                through_order=max_order,
                locked_chapters=locked,
                tail_batch=tail,
                volumes=volumes,
                refresh_foreshadowings=refresh_foreshadowings,
            )
            expected = len(tail)
        data = await call_outline_llm(
            router, prompt, temperature=0.35, expected_chapters=expected
        )
        revised_count = await apply_outline_revision_in_place(
            db, book_id, chapters, data, names, protagonist, from_order_index=from_order
        )
        if refresh_foreshadowings:
            if from_order <= 1:
                fs_count = await replace_book_foreshadowings(db, book_id, data)
            else:
                fs_count = await merge_tail_foreshadowings(db, book_id, data, from_order)
    meta = dict(book.metadata_ or {})
    meta["last_outline_feedback"] = feedback[:500]
    meta["last_outline_revise_from"] = from_order
    book.metadata_ = meta
    return len(chapters), revised_count, fs_count, from_order
