"""清空单章正文并同步清理与该章绑定的衍生数据."""

from __future__ import annotations

import uuid

from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import (
    Chapter,
    ChapterSummary,
    CharacterState,
    FeedbackAnnotation,
    Foreshadowing,
    ForeshadowGraphSnapshot,
    GenerationRun,
    BeatPlan,
    ConsistencyReport,
    NarrativeStateEvent,
    ScenePlan,
    StateMutationLog,
    StoryTimelineSnapshot,
)
from app.vector_store import get_vector_store


async def clear_chapter_content_and_sync(
    db: AsyncSession,
    chapter_id: uuid.UUID,
    *,
    reset_status: bool = True,
) -> tuple[Chapter, dict[str, int]]:
    """
    清空章节正文与摘要，并清理向量记忆、摘要表、生成记录、连贯性元数据等。
    保留章节结构、大纲快照与标题（便于重新写作）。
    返回 (chapter, stats)。
    """
    result = await db.execute(select(Chapter).where(Chapter.id == chapter_id))
    chapter = result.scalar_one_or_none()
    if not chapter:
        raise ValueError("Chapter not found")

    had_body = bool((chapter.content or "").strip())
    chapter.content = ""
    chapter.summary = ""
    if reset_status and chapter.status in ("generated", "published"):
        chapter.status = "draft"

    meta = dict(chapter.generation_meta or {})
    for key in (
        "consistency_issues",
        "consistency_auto_fixed",
        "consistency_checked_at",
        "pace_issues",
        "pace_metrics",
        "pace_passed",
        "pace_auto_fixed",
        "pace_checked_at",
        "pace_repair_attempts",
        "rule_engine_version",
        "diagnosis_snapshot",
        "diagnosis_auto_fixed",
        "model_id",
        "prompt_hash",
        "token_usage",
        "last_regenerate_mode",
        "last_user_feedback",
        "narrative_state_version",
        "narrative_state_mutation",
        "narrative_state_mutation_hash",
        "narrative_state_mutation_applied",
        "narrative_state_mutation_applied_at",
    ):
        meta.pop(key, None)
    chapter.generation_meta = meta

    stats: dict[str, int] = {}

    r = await db.execute(delete(ChapterSummary).where(ChapterSummary.chapter_id == chapter_id))
    stats["chapter_summaries"] = r.rowcount or 0

    r = await db.execute(delete(StateMutationLog).where(StateMutationLog.chapter_id == chapter_id))
    stats["state_mutation_logs"] = r.rowcount or 0

    r = await db.execute(delete(NarrativeStateEvent).where(NarrativeStateEvent.chapter_id == chapter_id))
    stats["narrative_state_events"] = r.rowcount or 0

    r = await db.execute(delete(GenerationRun).where(GenerationRun.chapter_id == chapter_id))
    stats["generation_runs"] = r.rowcount or 0

    r = await db.execute(delete(BeatPlan).where(BeatPlan.chapter_id == chapter_id))
    stats["beat_plans"] = r.rowcount or 0

    r = await db.execute(delete(ScenePlan).where(ScenePlan.chapter_id == chapter_id))
    stats["scene_plans"] = r.rowcount or 0

    r = await db.execute(delete(ConsistencyReport).where(ConsistencyReport.chapter_id == chapter_id))
    stats["consistency_reports"] = r.rowcount or 0

    r = await db.execute(delete(ForeshadowGraphSnapshot).where(ForeshadowGraphSnapshot.chapter_id == chapter_id))
    stats["foreshadow_graph_snapshots"] = r.rowcount or 0

    r = await db.execute(delete(StoryTimelineSnapshot).where(StoryTimelineSnapshot.chapter_id == chapter_id))
    stats["story_timeline_snapshots"] = r.rowcount or 0

    r = await db.execute(delete(FeedbackAnnotation).where(FeedbackAnnotation.chapter_id == chapter_id))
    stats["feedback_annotations"] = r.rowcount or 0

    r = await db.execute(delete(CharacterState).where(CharacterState.chapter_id == chapter_id))
    stats["character_states"] = r.rowcount or 0

    r = await db.execute(
        update(Foreshadowing)
        .where(Foreshadowing.planted_chapter_id == chapter_id)
        .values(planted_chapter_id=None)
    )
    stats["foreshadowing_unplanted"] = r.rowcount or 0

    r = await db.execute(
        update(Foreshadowing)
        .where(
            Foreshadowing.resolved_chapter_id == chapter_id,
            Foreshadowing.book_id == chapter.book_id,
        )
        .values(resolved_chapter_id=None, status="open")
    )
    stats["foreshadowing_reopened"] = r.rowcount or 0

    await get_vector_store().delete_async("chapter_summaries", f"ch_{chapter_id}")

    await db.flush()

    stats["had_body"] = 1 if had_body else 0
    return chapter, stats
