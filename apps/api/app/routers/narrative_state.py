from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import get_current_user
from app.database import get_db
from app.models import Book, Chapter, User
from app.services.narrative_state import (
    BeatPlanner,
    ConsistencyGate,
    ScenePlanner,
    StateMutationEngine,
    StoryRuntimeEngine,
)
from webnovel_shared.schemas import (
    BeatPlanOut,
    ConsistencyGateReportOut,
    NarrativeRebuildOut,
    NarrativeStateOverviewOut,
    ScenePlanOut,
    ChapterGenerateResult,
)

router = APIRouter(tags=["narrative-state"])


async def _refresh_overview_orms(db: AsyncSession, overview: dict) -> None:
    """Flush 后 ORM 会 expire；Pydantic 同步读字段会触发 async 懒加载导致 500。"""
    singles = (
        overview.get("runtime"),
        overview.get("latest_timeline"),
        overview.get("latest_scene_plan"),
        overview.get("latest_beat_plan"),
        overview.get("latest_foreshadow_graph"),
        overview.get("latest_consistency_report"),
        overview.get("latest_mutation_log"),
    )
    for obj in singles:
        if obj is not None:
            await db.refresh(obj)
    for key in ("character_machines", "relationship_states", "arc_states", "recent_events"):
        for obj in overview.get(key) or []:
            await db.refresh(obj)


async def _overview_out(db: AsyncSession, overview: dict) -> NarrativeStateOverviewOut:
    await _refresh_overview_orms(db, overview)
    return NarrativeStateOverviewOut(**overview)


async def _get_owned_book(db: AsyncSession, book_id: uuid.UUID, user_id: uuid.UUID) -> Book:
    role_result = await db.execute(select(User.role).where(User.id == user_id))
    query = select(Book).where(Book.id == book_id)
    if role_result.scalar_one_or_none() != "admin":
        query = query.where(Book.user_id == user_id)
    result = await db.execute(query)
    book = result.scalar_one_or_none()
    if not book:
        raise HTTPException(status_code=404, detail="Book not found")
    return book


async def _get_owned_chapter(
    db: AsyncSession,
    chapter_id: uuid.UUID,
    user_id: uuid.UUID,
) -> Chapter:
    result = await db.execute(select(Chapter).where(Chapter.id == chapter_id))
    chapter = result.scalar_one_or_none()
    if not chapter:
        raise HTTPException(status_code=404, detail="Chapter not found")
    await _get_owned_book(db, chapter.book_id, user_id)
    return chapter


@router.get("/books/{book_id}/narrative-state", response_model=NarrativeStateOverviewOut)
async def get_narrative_state(
    book_id: uuid.UUID,
    chapter_id: uuid.UUID | None = Query(None, description="指定章节时返回该章节的 Scene/Beat/Gate/Mutation 相关快照"),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await _get_owned_book(db, book_id, user.id)
    overview = await StoryRuntimeEngine(db).overview(book_id, chapter_id)
    return await _overview_out(db, overview)


@router.post("/books/{book_id}/narrative-state/rebuild", response_model=NarrativeRebuildOut)
async def rebuild_narrative_state(
    book_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await _get_owned_book(db, book_id, user.id)
    engine = StoryRuntimeEngine(db)
    runtime = await engine.load(book_id, rebuild=True)
    await db.refresh(runtime)
    overview = await engine.overview(book_id)
    return NarrativeRebuildOut(
        message="Narrative State Engine 已重建",
        runtime=runtime,
        character_machines=len(overview["character_machines"]),
        relationship_states=len(overview["relationship_states"]),
        arc_states=len(overview["arc_states"]),
        timeline_snapshots=1 if overview["latest_timeline"] else 0,
        foreshadow_graph_snapshots=1 if overview["latest_foreshadow_graph"] else 0,
    )


@router.post("/chapters/{chapter_id}/scene-plan/rebuild", response_model=ScenePlanOut)
async def rebuild_scene_plan(
    chapter_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    chapter = await _get_owned_chapter(db, chapter_id, user.id)
    runtime = await StoryRuntimeEngine(db).load(chapter.book_id, chapter_id)
    return await ScenePlanner(db).plan(chapter_id, runtime.state_data, force=True)


@router.post("/chapters/{chapter_id}/beat-plan/rebuild", response_model=BeatPlanOut)
async def rebuild_beat_plan(
    chapter_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    chapter = await _get_owned_chapter(db, chapter_id, user.id)
    runtime = await StoryRuntimeEngine(db).load(chapter.book_id, chapter_id)
    scene_plan = await ScenePlanner(db).plan(chapter_id, runtime.state_data)
    return await BeatPlanner(db).plan(chapter_id, runtime.state_data, scene_plan, force=True)


@router.post("/chapters/{chapter_id}/consistency-gate/run", response_model=ConsistencyGateReportOut)
async def run_consistency_gate(
    chapter_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    chapter = await _get_owned_chapter(db, chapter_id, user.id)
    runtime = await StoryRuntimeEngine(db).load(chapter.book_id, chapter_id)
    scene_plan = await ScenePlanner(db).plan(chapter_id, runtime.state_data)
    beat_plan = await BeatPlanner(db).plan(chapter_id, runtime.state_data, scene_plan)
    return await ConsistencyGate(db).validate(chapter_id, runtime.state_data, scene_plan, beat_plan, force=True)


def _chapter_result_from_existing(chapter: Chapter) -> ChapterGenerateResult:
    return ChapterGenerateResult(
        title=chapter.title,
        content=chapter.content,
        summary=chapter.summary or "",
        new_foreshadowing=[],
        resolved_foreshadowing_ids=[],
        character_state_updates=[],
        emotion_curve_actual=[],
    )


@router.post("/chapters/{chapter_id}/state-mutation/preview")
async def preview_state_mutation(
    chapter_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    chapter = await _get_owned_chapter(db, chapter_id, user.id)
    if not (chapter.content or "").strip():
        raise HTTPException(status_code=400, detail="章节正文为空，无法提取状态变更")
    mutation = await StateMutationEngine(db).preview_after_generation(chapter, _chapter_result_from_existing(chapter))
    return {"message": "状态变更预览已生成", "mutation": mutation}


@router.post("/chapters/{chapter_id}/state-mutation/apply")
async def apply_state_mutation(
    chapter_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    chapter = await _get_owned_chapter(db, chapter_id, user.id)
    if not (chapter.content or "").strip():
        raise HTTPException(status_code=400, detail="章节正文为空，无法提取状态变更")
    result = _chapter_result_from_existing(chapter)
    mutation = await StateMutationEngine(db).mutate_after_generation(chapter, result)
    return {"message": "状态变更已应用", "mutation": mutation}
