import uuid

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import get_current_user
from app.database import get_db
from app.models import Book, Chapter, User
from app.services.chapter_diagnosis import ChapterDiagnosisService
from app.services.chapter_diagnosis.issue_utils import compute_health_score
from app.services.narrative_state.beat_planner import BeatPlanner
from app.services.narrative_state.consistency_gate import ConsistencyGate
from app.services.narrative_state.runtime import StoryRuntimeEngine
from app.services.narrative_state.scene_planner import ScenePlanner
from app.services.workbench_records import (
    create_ai_operation,
    save_context_snapshot,
    save_continuity_snapshot,
    save_diagnosis_report,
)

router = APIRouter(prefix="/authoring", tags=["authoring"])


async def _chapter_for_user(db: AsyncSession, chapter_id: uuid.UUID, user_id: uuid.UUID) -> Chapter:
    result = await db.execute(
        select(Chapter)
        .join(Book, Chapter.book_id == Book.id)
        .where(Chapter.id == chapter_id, Book.user_id == user_id)
    )
    chapter = result.scalar_one_or_none()
    if not chapter:
        raise HTTPException(status_code=404, detail="Chapter not found")
    return chapter


@router.post("/chapters/{chapter_id}/context-snapshot")
async def create_context_snapshot(
    chapter_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    chapter = await _chapter_for_user(db, chapter_id, user.id)
    operation = await create_ai_operation(
        db,
        book_id=chapter.book_id,
        chapter_id=chapter.id,
        operation_type="context_snapshot",
        product_label="创作上下文包",
    )
    snapshot = await save_context_snapshot(db, chapter, operation=operation, source="manual")
    return {
        "id": str(snapshot.id),
        "context_hash": snapshot.context_hash,
        "version": snapshot.version,
        "context": snapshot.context_data,
    }


@router.post("/chapters/{chapter_id}/diagnosis")
async def run_novel_diagnosis(
    chapter_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    chapter = await _chapter_for_user(db, chapter_id, user.id)
    if not (chapter.content or "").strip():
        raise HTTPException(status_code=400, detail="请先写入正文，再运行 AI小说诊断")
    operation = await create_ai_operation(
        db,
        book_id=chapter.book_id,
        chapter_id=chapter.id,
        operation_type="novel_diagnosis",
        product_label="AI小说诊断",
    )
    issues, metrics, summary = await ChapterDiagnosisService(db).run_and_persist(
        chapter, chapter.book_id, chapter.id, chapter.content
    )
    score = compute_health_score(issues)
    report = await save_diagnosis_report(
        db,
        chapter,
        issues=issues,
        metrics=metrics,
        summary=summary,
        score=score,
        operation=operation,
        extra={"source": "authoring_facade"},
    )
    return {"id": str(report.id), "summary": summary, "score": score, "issues": report.report_data["issues"], "metrics": report.report_data["metrics"]}


@router.post("/chapters/{chapter_id}/continuity")
async def run_continuity_check(
    chapter_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    chapter = await _chapter_for_user(db, chapter_id, user.id)
    operation = await create_ai_operation(
        db,
        book_id=chapter.book_id,
        chapter_id=chapter.id,
        operation_type="continuity_check",
        product_label="一致性检查",
    )
    runtime = await StoryRuntimeEngine(db).load(chapter.book_id, chapter.id)
    scene_plan = await ScenePlanner(db).plan(chapter.id, runtime.state_data)
    beat_plan = await BeatPlanner(db).plan(chapter.id, runtime.state_data, scene_plan)
    report = await ConsistencyGate(db).validate(chapter.id, runtime.state_data, scene_plan, beat_plan, force=True)
    snapshot = await save_continuity_snapshot(db, chapter, operation=operation, source="manual_check")
    return {
        "report_id": str(report.id),
        "snapshot_id": str(snapshot.id),
        "status": report.status,
        "issues": report.report_data.get("issues", []),
        "summary": "这一章和前文有冲突" if report.status == "blocking" else "一致性检查通过",
    }
