from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.models import (
    AiOperationRun,
    Chapter,
    ChapterContextSnapshot,
    ChapterContinuitySnapshot,
    NovelDiagnosisReport,
)
from app.services.memory import MemoryService
from app.services.narrative_state.event_log import stable_state_hash
from app.services.narrative_state.runtime import StoryRuntimeEngine
from webnovel_shared.schemas import DiagnosisIssue, DiagnosisMetrics


async def create_ai_operation(
    db: AsyncSession,
    *,
    book_id: uuid.UUID,
    chapter_id: uuid.UUID | None,
    operation_type: str,
    product_label: str,
    status: str = "completed",
    generation_run_id: uuid.UUID | None = None,
    model_id: str = "",
    token_usage: dict | None = None,
    audit_data: dict | None = None,
) -> AiOperationRun:
    run = AiOperationRun(
        book_id=book_id,
        chapter_id=chapter_id,
        generation_run_id=generation_run_id,
        operation_type=operation_type,
        product_label=product_label,
        status=status,
        model_id=model_id or "",
        token_usage=token_usage or {},
        audit_data=audit_data or {},
    )
    db.add(run)
    await db.flush()
    return run


async def save_context_snapshot(
    db: AsyncSession,
    chapter: Chapter,
    *,
    operation: AiOperationRun | None = None,
    source: str = "manual_save",
) -> ChapterContextSnapshot:
    memory = await MemoryService(db).build_context(chapter.book_id, chapter.id)
    runtime = await StoryRuntimeEngine(db).load(chapter.book_id, chapter.id)
    payload: dict[str, Any] = {
        "source": source,
        "chapter": {
            "id": str(chapter.id),
            "order_index": chapter.order_index,
            "title": chapter.title,
            "outline": chapter.outline_snapshot or {},
        },
        "memory": memory.model_dump(mode="json"),
        "runtime": runtime.state_data or {},
    }
    snap = ChapterContextSnapshot(
        book_id=chapter.book_id,
        chapter_id=chapter.id,
        operation_id=operation.id if operation else None,
        context_data=payload,
        context_hash=stable_state_hash(payload),
        version="context-v1",
    )
    db.add(snap)
    await db.flush()
    return snap


async def save_diagnosis_report(
    db: AsyncSession,
    chapter: Chapter,
    *,
    issues: list[DiagnosisIssue],
    metrics: DiagnosisMetrics,
    summary: str,
    score: int,
    operation: AiOperationRun | None = None,
    extra: dict | None = None,
) -> NovelDiagnosisReport:
    payload = {
        "summary": summary,
        "issues": [issue.model_dump(mode="json") for issue in issues],
        "metrics": metrics.model_dump(mode="json"),
        "score": score,
        **(extra or {}),
    }
    report = NovelDiagnosisReport(
        book_id=chapter.book_id,
        chapter_id=chapter.id,
        operation_id=operation.id if operation else None,
        report_data=payload,
        status="completed",
        score=int(score or 0),
    )
    db.add(report)
    await db.flush()
    return report


async def save_continuity_snapshot(
    db: AsyncSession,
    chapter: Chapter,
    *,
    operation: AiOperationRun | None = None,
    source: str = "manual_save",
) -> ChapterContinuitySnapshot:
    overview = await StoryRuntimeEngine(db).overview(chapter.book_id, chapter.id)
    runtime = overview.get("runtime")
    state = runtime.state_data if runtime else {}
    payload = {
        "source": source,
        "chapter": {
            "id": str(chapter.id),
            "order_index": chapter.order_index,
            "title": chapter.title,
            "summary": chapter.summary or "",
        },
        "characters": state.get("characters", []) if isinstance(state, dict) else [],
        "relationships": state.get("relationships", []) if isinstance(state, dict) else [],
        "timeline": state.get("timeline", {}) if isinstance(state, dict) else {},
        "arcs": state.get("arcs", []) if isinstance(state, dict) else [],
        "foreshadow_graph": state.get("foreshadow_graph", {}) if isinstance(state, dict) else {},
        "latest_consistency_report": (
            overview.get("latest_consistency_report").report_data
            if overview.get("latest_consistency_report")
            else {}
        ),
        "recent_events": [
            {
                "event_type": event.event_type,
                "status": event.status,
                "chapter_order": event.chapter_order,
            }
            for event in (overview.get("recent_events") or [])[:12]
        ],
    }
    snap = ChapterContinuitySnapshot(
        book_id=chapter.book_id,
        chapter_id=chapter.id,
        operation_id=operation.id if operation else None,
        chapter_order=chapter.order_index,
        snapshot_data=payload,
        source=source,
    )
    db.add(snap)
    await db.flush()
    return snap
