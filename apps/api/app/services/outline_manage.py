"""大纲与章节结构清理（重置 / 重新生成前）."""

from __future__ import annotations

import uuid

from sqlalchemy import delete, func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import (
    AiOperationRun,
    Book,
    BookMember,
    BeatPlan,
    Chapter,
    ChapterContextSnapshot,
    ChapterContinuitySnapshot,
    ChapterSummary,
    Character,
    CharacterGraphCorrection,
    CharacterGraphSnapshot,
    CharacterRelationshipState,
    CharacterState,
    CharacterStateMachine,
    ConsistencyReport,
    ExampleFragment,
    FeedbackAnnotation,
    ForeshadowGraphSnapshot,
    Foreshadowing,
    GenerationRun,
    ModelVersion,
    NarrativeStateEvent,
    NovelDiagnosisReport,
    ScenePlan,
    StyleProfile,
    StateMutationLog,
    StoryArcState,
    StoryRuntimeState,
    StoryTimelineSnapshot,
    Volume,
    WorldSetting,
)
from app.services.novel_rule_engine import enrich_outline_with_chapter_card, get_novel_config


async def _detach_chapter_references(db: AsyncSession, chapter_ids: list[uuid.UUID]) -> None:
    """解除伏笔、协作成员等对即将删除章节的引用，避免外键冲突。"""
    if not chapter_ids:
        return
    await db.execute(
        update(BookMember)
        .where(BookMember.assigned_chapter_id.in_(chapter_ids))
        .values(assigned_chapter_id=None)
    )
    await db.execute(
        update(Foreshadowing)
        .where(Foreshadowing.planted_chapter_id.in_(chapter_ids))
        .values(planted_chapter_id=None)
    )
    await db.execute(
        update(Foreshadowing)
        .where(Foreshadowing.resolved_chapter_id.in_(chapter_ids))
        .values(resolved_chapter_id=None, status="open")
    )


async def _delete_chapter_product_records(db: AsyncSession, chapter_ids: list[uuid.UUID]) -> None:
    """删除章节派生的工作台记录，先删引用 AI 操作的下游表。"""
    if not chapter_ids:
        return

    generation_run_result = await db.execute(
        select(GenerationRun.id).where(GenerationRun.chapter_id.in_(chapter_ids))
    )
    generation_run_ids = [row[0] for row in generation_run_result.all()]

    operation_filters = [AiOperationRun.chapter_id.in_(chapter_ids)]
    if generation_run_ids:
        operation_filters.append(AiOperationRun.generation_run_id.in_(generation_run_ids))
    operation_result = await db.execute(
        select(AiOperationRun.id).where(or_(*operation_filters))
    )
    operation_ids = [row[0] for row in operation_result.all()]

    for model in (
        ChapterContextSnapshot,
        NovelDiagnosisReport,
        ChapterContinuitySnapshot,
    ):
        filters = [model.chapter_id.in_(chapter_ids)]
        if operation_ids:
            filters.append(model.operation_id.in_(operation_ids))
        await db.execute(delete(model).where(or_(*filters)))

    if operation_ids:
        await db.execute(delete(AiOperationRun).where(AiOperationRun.id.in_(operation_ids)))


async def _delete_book_product_records(db: AsyncSession, book_id: uuid.UUID) -> None:
    """删除整书派生的工作台记录，供删除书籍时使用。"""
    await db.execute(
        delete(ChapterContextSnapshot).where(ChapterContextSnapshot.book_id == book_id)
    )
    await db.execute(
        delete(NovelDiagnosisReport).where(NovelDiagnosisReport.book_id == book_id)
    )
    await db.execute(
        delete(ChapterContinuitySnapshot).where(ChapterContinuitySnapshot.book_id == book_id)
    )
    await db.execute(delete(AiOperationRun).where(AiOperationRun.book_id == book_id))


async def _delete_chapters_and_related(db: AsyncSession, chapter_ids: list[uuid.UUID]) -> None:
    if not chapter_ids:
        return
    ids = chapter_ids
    await _detach_chapter_references(db, ids)
    await _delete_chapter_product_records(db, ids)
    await db.execute(delete(StateMutationLog).where(StateMutationLog.chapter_id.in_(ids)))
    await db.execute(
        update(NarrativeStateEvent)
        .where(NarrativeStateEvent.chapter_id.in_(ids))
        .values(superseded_by_event_id=None)
    )
    await db.execute(delete(NarrativeStateEvent).where(NarrativeStateEvent.chapter_id.in_(ids)))
    await db.execute(delete(CharacterGraphSnapshot).where(CharacterGraphSnapshot.chapter_id.in_(ids)))
    await db.execute(delete(BeatPlan).where(BeatPlan.chapter_id.in_(ids)))
    await db.execute(delete(ScenePlan).where(ScenePlan.chapter_id.in_(ids)))
    await db.execute(delete(ConsistencyReport).where(ConsistencyReport.chapter_id.in_(ids)))
    await db.execute(delete(ForeshadowGraphSnapshot).where(ForeshadowGraphSnapshot.chapter_id.in_(ids)))
    await db.execute(delete(StoryTimelineSnapshot).where(StoryTimelineSnapshot.chapter_id.in_(ids)))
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


async def prune_empty_volumes(db: AsyncSession, book_id: uuid.UUID) -> int:
    """删除本书下已无章节的分卷，返回删除的分卷数。"""
    vol_r = await db.execute(select(Volume).where(Volume.book_id == book_id))
    removed = 0
    for vol in vol_r.scalars().all():
        cnt_r = await db.execute(
            select(func.count()).select_from(Chapter).where(Chapter.volume_id == vol.id)
        )
        if int(cnt_r.scalar() or 0) == 0:
            await db.delete(vol)
            removed += 1
    if removed:
        await db.flush()
    return removed


async def clear_outline(db: AsyncSession, book_id: uuid.UUID) -> int:
    """删除本书全部分卷与章节及相关记录，返回删除的章节数。"""
    chapter_ids_subq = select(Chapter.id).where(Chapter.book_id == book_id)

    await db.execute(delete(Foreshadowing).where(Foreshadowing.book_id == book_id))
    count_r = await db.execute(select(Chapter.id).where(Chapter.book_id == book_id))
    ids = [row[0] for row in count_r.all()]
    count = len(ids)
    await _delete_chapters_and_related(db, ids)
    await _delete_book_nse_state(db, book_id)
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
    await db.execute(delete(CharacterGraphCorrection).where(CharacterGraphCorrection.book_id == book_id))
    await db.execute(delete(CharacterGraphSnapshot).where(CharacterGraphSnapshot.book_id == book_id))
    await _delete_book_product_records(db, book_id)
    await db.execute(delete(StateMutationLog).where(StateMutationLog.book_id == book_id))
    await db.execute(
        update(NarrativeStateEvent)
        .where(NarrativeStateEvent.book_id == book_id)
        .values(superseded_by_event_id=None)
    )
    await db.execute(delete(NarrativeStateEvent).where(NarrativeStateEvent.book_id == book_id))
    await db.execute(delete(BeatPlan).where(BeatPlan.book_id == book_id))
    await db.execute(delete(ScenePlan).where(ScenePlan.book_id == book_id))
    await db.execute(delete(ConsistencyReport).where(ConsistencyReport.book_id == book_id))
    await db.execute(delete(ForeshadowGraphSnapshot).where(ForeshadowGraphSnapshot.book_id == book_id))
    await db.execute(delete(StoryTimelineSnapshot).where(StoryTimelineSnapshot.book_id == book_id))
    await db.execute(delete(StoryArcState).where(StoryArcState.book_id == book_id))
    await db.execute(delete(CharacterRelationshipState).where(CharacterRelationshipState.book_id == book_id))
    await db.execute(delete(CharacterStateMachine).where(CharacterStateMachine.book_id == book_id))
    await db.execute(delete(StoryRuntimeState).where(StoryRuntimeState.book_id == book_id))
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


async def _delete_book_nse_state(db: AsyncSession, book_id: uuid.UUID) -> None:
    await db.execute(delete(StateMutationLog).where(StateMutationLog.book_id == book_id))
    await db.execute(
        update(NarrativeStateEvent)
        .where(NarrativeStateEvent.book_id == book_id)
        .values(superseded_by_event_id=None)
    )
    await db.execute(delete(NarrativeStateEvent).where(NarrativeStateEvent.book_id == book_id))
    await db.execute(delete(BeatPlan).where(BeatPlan.book_id == book_id))
    await db.execute(delete(ScenePlan).where(ScenePlan.book_id == book_id))
    await db.execute(delete(ConsistencyReport).where(ConsistencyReport.book_id == book_id))
    await db.execute(delete(ForeshadowGraphSnapshot).where(ForeshadowGraphSnapshot.book_id == book_id))
    await db.execute(delete(StoryTimelineSnapshot).where(StoryTimelineSnapshot.book_id == book_id))
    await db.execute(delete(StoryArcState).where(StoryArcState.book_id == book_id))
    await db.execute(delete(CharacterRelationshipState).where(CharacterRelationshipState.book_id == book_id))
    await db.execute(delete(CharacterStateMachine).where(CharacterStateMachine.book_id == book_id))
    await db.execute(delete(StoryRuntimeState).where(StoryRuntimeState.book_id == book_id))


async def create_starter_chapter(db: AsyncSession, book_id: uuid.UUID) -> Chapter:
    """重置后创建默认第一卷第一章（无 AI）。"""
    vol = Volume(book_id=book_id, title="第一卷", order_index=0)
    db.add(vol)
    await db.flush()
    book_r = await db.execute(select(Book).where(Book.id == book_id))
    book = book_r.scalar_one()
    ch = Chapter(
        book_id=book_id,
        volume_id=vol.id,
        order_index=1,
        title="第一章",
    )
    ch.outline_snapshot = enrich_outline_with_chapter_card(
        book,
        ch,
        {
            "core_events": ["开篇引入主角"],
            "shuangdian_type": "实力展示",
            "emotion_curve": ["压抑", "爆发"],
            "target_words": 3000,
        },
        config=get_novel_config(book),
    )
    db.add(ch)
    await db.flush()
    return ch


async def _get_or_create_default_volume(db: AsyncSession, book_id: uuid.UUID) -> Volume:
    result = await db.execute(
        select(Volume)
        .where(Volume.book_id == book_id)
        .order_by(Volume.order_index.desc())
        .limit(1)
    )
    vol = result.scalar_one_or_none()
    if vol:
        return vol
    vol = Volume(book_id=book_id, title="第一卷", order_index=0)
    db.add(vol)
    await db.flush()
    return vol


async def renumber_chapters(db: AsyncSession, book_id: uuid.UUID) -> int:
    """按当前 order_index 排序后重编号为 1..n。"""
    result = await db.execute(
        select(Chapter).where(Chapter.book_id == book_id).order_by(Chapter.order_index)
    )
    chapters = list(result.scalars().all())
    for i, ch in enumerate(chapters, start=1):
        ch.order_index = i
    await db.flush()
    return len(chapters)


async def ensure_chapter_placeholders(
    db: AsyncSession,
    book_id: uuid.UUID,
    target_count: int,
) -> int:
    """按目标章节数创建占位章（仅序号与默认标题，无 AI 目录）。"""
    if target_count < 1:
        return 0
    vol = await _get_or_create_default_volume(db, book_id)
    result = await db.execute(
        select(Chapter).where(Chapter.book_id == book_id).order_by(Chapter.order_index)
    )
    existing = list(result.scalars().all())
    current = len(existing)
    if current >= target_count:
        return current
    max_order = max((c.order_index for c in existing), default=0)
    book_r = await db.execute(select(Book).where(Book.id == book_id))
    book = book_r.scalar_one()
    config = get_novel_config(book)
    for i in range(current + 1, target_count + 1):
        max_order += 1
        ch = Chapter(
            book_id=book_id,
            volume_id=vol.id,
            order_index=max_order,
            title=f"第{max_order}章",
        )
        ch.outline_snapshot = enrich_outline_with_chapter_card(
            book,
            ch,
            {
                "core_events": [],
                "shuangdian_type": "",
                "emotion_curve": [],
                "target_words": 2000,
            },
            config=config,
        )
        db.add(ch)
    await db.flush()
    return target_count


async def add_manual_chapter(
    db: AsyncSession,
    book_id: uuid.UUID,
    *,
    title: str = "新章节",
    insert_after: int | None = None,
) -> Chapter:
    """手动添加章节。insert_after 为 0 表示插到开头前；None 表示追加到末尾。"""
    vol = await _get_or_create_default_volume(db, book_id)
    result = await db.execute(
        select(Chapter).where(Chapter.book_id == book_id).order_by(Chapter.order_index)
    )
    existing = list(result.scalars().all())
    max_order = max((c.order_index for c in existing), default=0)

    if insert_after is None:
        new_order = max_order + 1
    elif insert_after <= 0:
        new_order = 1
        for ch in existing:
            if ch.order_index >= new_order:
                ch.order_index += 1
    else:
        new_order = min(insert_after, max_order) + 1
        for ch in existing:
            if ch.order_index >= new_order:
                ch.order_index += 1

    clean_title = (title or "").strip() or f"第{new_order}章"
    book_r = await db.execute(select(Book).where(Book.id == book_id))
    book = book_r.scalar_one()
    ch = Chapter(
        book_id=book_id,
        volume_id=vol.id,
        order_index=new_order,
        title=clean_title,
    )
    ch.outline_snapshot = enrich_outline_with_chapter_card(
        book,
        ch,
        {
            "core_events": [],
            "shuangdian_type": "",
            "emotion_curve": [],
            "target_words": 3000,
        },
        config=get_novel_config(book),
    )
    db.add(ch)
    await db.flush()
    await renumber_chapters(db, book_id)
    await db.refresh(ch)
    return ch


async def delete_chapter_and_renumber(
    db: AsyncSession, book_id: uuid.UUID, chapter_id: uuid.UUID
) -> int:
    """删除单章并重排后续章节序号，返回剩余章节数。"""
    deleted, remaining = await delete_chapters_batch_and_renumber(db, book_id, [chapter_id])
    if deleted == 0:
        raise ValueError("Chapter not found")
    return remaining


async def delete_chapters_batch_and_renumber(
    db: AsyncSession, book_id: uuid.UUID, chapter_ids: list[uuid.UUID]
) -> tuple[int, int]:
    """批量删除章节并重排序号，返回 (删除数, 剩余章节数)。"""
    if not chapter_ids:
        remaining = await renumber_chapters(db, book_id)
        return 0, remaining

    unique_ids = list(dict.fromkeys(chapter_ids))
    result = await db.execute(
        select(Chapter.id).where(Chapter.book_id == book_id, Chapter.id.in_(unique_ids))
    )
    found_ids = [row[0] for row in result.all()]
    if len(found_ids) != len(unique_ids):
        raise ValueError("One or more chapters not found")

    await _delete_chapters_and_related(db, found_ids)
    remaining = await renumber_chapters(db, book_id)
    return len(found_ids), remaining
