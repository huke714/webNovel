"""大纲与章节结构清理（重置 / 重新生成前）."""

from __future__ import annotations

import uuid

from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import (
    Book,
    BookMember,
    Chapter,
    ChapterSummary,
    Character,
    CharacterState,
    ExampleFragment,
    FeedbackAnnotation,
    Foreshadowing,
    GenerationRun,
    ModelVersion,
    StyleProfile,
    Volume,
    WorldSetting,
)


async def _delete_chapters_and_related(db: AsyncSession, chapter_ids: list[uuid.UUID]) -> None:
    if not chapter_ids:
        return
    ids = chapter_ids
    await db.execute(delete(CharacterState).where(CharacterState.chapter_id.in_(ids)))
    await db.execute(delete(GenerationRun).where(GenerationRun.chapter_id.in_(ids)))
    await db.execute(delete(FeedbackAnnotation).where(FeedbackAnnotation.chapter_id.in_(ids)))
    await db.execute(delete(ChapterSummary).where(ChapterSummary.chapter_id.in_(ids)))
    await db.execute(delete(Chapter).where(Chapter.id.in_(ids)))


async def clear_chapters_from_order(
    db: AsyncSession, book_id: uuid.UUID, from_order_index: int
) -> int:
    """删除 order_index >= from_order_index 的全部章节，返回删除数。"""
    result = await db.execute(
        select(Chapter.id).where(
            Chapter.book_id == book_id,
            Chapter.order_index >= from_order_index,
        )
    )
    ids = [row[0] for row in result.all()]
    await _delete_chapters_and_related(db, ids)
    await db.flush()
    return len(ids)


async def clear_chapters_in_range(
    db: AsyncSession, book_id: uuid.UUID, start_order: int, end_order: int
) -> int:
    """删除 order_index 在 [start_order, end_order] 内的章节，返回删除数。"""
    result = await db.execute(
        select(Chapter.id).where(
            Chapter.book_id == book_id,
            Chapter.order_index >= start_order,
            Chapter.order_index <= end_order,
        )
    )
    ids = [row[0] for row in result.all()]
    await _delete_chapters_and_related(db, ids)
    await db.flush()
    return len(ids)


async def clear_outline(db: AsyncSession, book_id: uuid.UUID) -> int:
    """删除本书全部分卷与章节及相关记录，返回删除的章节数。"""
    chapter_ids_subq = select(Chapter.id).where(Chapter.book_id == book_id)

    await db.execute(delete(Foreshadowing).where(Foreshadowing.book_id == book_id))
    count_r = await db.execute(select(Chapter.id).where(Chapter.book_id == book_id))
    ids = [row[0] for row in count_r.all()]
    count = len(ids)
    await _delete_chapters_and_related(db, ids)
    await db.execute(delete(Volume).where(Volume.book_id == book_id))
    await db.flush()
    return count


async def purge_book_for_delete(db: AsyncSession, book_id: uuid.UUID) -> None:
    """删除书籍前清理全部关联行（章节、人物、世界观、伏笔等）。"""
    chapter_ids_subq = select(Chapter.id).where(Chapter.book_id == book_id)
    character_ids_subq = select(Character.id).where(Character.book_id == book_id)

    await db.execute(
        update(BookMember)
        .where(BookMember.book_id == book_id)
        .values(assigned_chapter_id=None)
    )
    await db.execute(
        update(Foreshadowing)
        .where(Foreshadowing.book_id == book_id)
        .values(planted_chapter_id=None, resolved_chapter_id=None)
    )
    await db.execute(delete(CharacterState).where(CharacterState.character_id.in_(character_ids_subq)))
    await db.execute(delete(CharacterState).where(CharacterState.chapter_id.in_(chapter_ids_subq)))
    await db.execute(delete(GenerationRun).where(GenerationRun.chapter_id.in_(chapter_ids_subq)))
    await db.execute(delete(FeedbackAnnotation).where(FeedbackAnnotation.chapter_id.in_(chapter_ids_subq)))
    await db.execute(delete(ChapterSummary).where(ChapterSummary.chapter_id.in_(chapter_ids_subq)))
    await db.execute(delete(Chapter).where(Chapter.book_id == book_id))
    await db.execute(delete(Volume).where(Volume.book_id == book_id))
    await db.execute(delete(Foreshadowing).where(Foreshadowing.book_id == book_id))
    await db.execute(delete(Character).where(Character.book_id == book_id))
    await db.execute(delete(WorldSetting).where(WorldSetting.book_id == book_id))
    await db.execute(delete(StyleProfile).where(StyleProfile.book_id == book_id))
    await db.execute(delete(BookMember).where(BookMember.book_id == book_id))
    await db.execute(
        update(ModelVersion).where(ModelVersion.book_id == book_id).values(book_id=None)
    )
    await db.execute(
        update(ExampleFragment).where(ExampleFragment.book_id == book_id).values(book_id=None)
    )
    await db.execute(update(Book).where(Book.id == book_id).values(model_version_id=None))
    await db.flush()


async def create_starter_chapter(db: AsyncSession, book_id: uuid.UUID) -> Chapter:
    """重置后创建默认第一卷第一章（无 AI）。"""
    vol = Volume(book_id=book_id, title="第一卷", order_index=0)
    db.add(vol)
    await db.flush()
    ch = Chapter(
        book_id=book_id,
        volume_id=vol.id,
        order_index=1,
        title="第一章",
        outline_snapshot={
            "core_events": ["开篇引入主角"],
            "shuangdian_type": "实力展示",
            "emotion_curve": ["压抑", "爆发"],
            "target_words": 3000,
        },
    )
    db.add(ch)
    await db.flush()
    return ch
