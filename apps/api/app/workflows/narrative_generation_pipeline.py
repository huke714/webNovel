"""NSE pre-generation pipeline: runtime → planners → gate → compact prompt context."""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import BeatPlan, Chapter, ScenePlan, StoryRuntimeState
from app.services.narrative_state import BeatPlanner, ConsistencyGate, ScenePlanner, StoryRuntimeEngine
from app.services.narrative_state.hard_rules import build_repair_hints
from app.workflows.narrative_prompt_format import (
    build_compact_narrative_context,
    collect_injected_foreshadowing,
)
from webnovel_model_router import ModelRouter


class NarrativeGateBlockedError(RuntimeError):
    def __init__(
        self,
        issues: list[dict[str, Any]],
        *,
        repair_attempts: int = 0,
        repair_hints: list[dict[str, str]] | None = None,
    ):
        self.issues = issues
        self.repair_attempts = repair_attempts
        self.repair_hints = repair_hints or build_repair_hints(issues)
        messages = []
        for issue in issues:
            message = str(issue.get("message") or issue.get("category") or "未知问题")
            if message not in messages:
                messages.append(message)
            if len(messages) == 3:
                break
        summary = "；".join(messages)
        super().__init__(f"Narrative State Gate 阻断生成：{summary or '请先修复生成前一致性问题'}")


@dataclass(slots=True)
class NarrativePrepareResult:
    """Output of pre-generation NSE pipeline for GenerationService."""

    context: dict[str, str]
    scene_plan_id: uuid.UUID | None = None
    beat_plan_id: uuid.UUID | None = None
    injected_foreshadowing: list[dict[str, str]] = field(default_factory=list)
    repair_attempts: int = 0
    gate_status: str = "passed"


async def prepare_narrative_context(
    db: AsyncSession,
    router: ModelRouter,
    chapter_id: uuid.UUID,
    *,
    force: bool = False,
    critical_foreshadowings: list[dict[str, Any]] | None = None,
) -> NarrativePrepareResult:
    """
    Load runtime, plan scenes/beats, validate gate, auto-repair on blocking, emit compact prompt blocks.
    """
    book_id = await _chapter_book_id(db, chapter_id)
    repair_attempts = 0
    rebuild_runtime = force

    while True:
        runtime = await StoryRuntimeEngine(db).load(
            chapter_id=chapter_id,
            book_id=book_id,
            rebuild=rebuild_runtime,
        )
        scene_plan = await ScenePlanner(db, router).plan(
            chapter_id, runtime.state_data, force=force or rebuild_runtime
        )
        beat_plan = await BeatPlanner(db, router).plan(
            chapter_id,
            runtime.state_data,
            scene_plan,
            force=force or rebuild_runtime,
        )
        gate = await ConsistencyGate(db, router).validate(
            chapter_id,
            runtime.state_data,
            scene_plan,
            beat_plan,
            force=force or rebuild_runtime,
        )

        if gate.status != "blocking":
            return _build_result(
                runtime,
                scene_plan,
                beat_plan,
                gate.report_data or {},
                critical_foreshadowings=critical_foreshadowings,
                repair_attempts=repair_attempts,
                gate_status=gate.status,
            )

        if repair_attempts == 0:
            repair_attempts = 1
            scene_plan = await ScenePlanner(db, router).plan(
                chapter_id, runtime.state_data, force=True
            )
            beat_plan = await BeatPlanner(db, router).plan(
                chapter_id, runtime.state_data, scene_plan, force=True
            )
            gate = await ConsistencyGate(db, router).validate(
                chapter_id,
                runtime.state_data,
                scene_plan,
                beat_plan,
                force=True,
            )
            if gate.status != "blocking":
                return _build_result(
                    runtime,
                    scene_plan,
                    beat_plan,
                    gate.report_data or {},
                    critical_foreshadowings=critical_foreshadowings,
                    repair_attempts=repair_attempts,
                    gate_status=gate.status,
                )

        if repair_attempts == 1:
            repair_attempts = 2
            rebuild_runtime = True
            force = True
            continue

        issues = [
            i
            for i in (gate.report_data or {}).get("issues", [])
            if i.get("severity") == "block"
        ]
        raise NarrativeGateBlockedError(issues, repair_attempts=repair_attempts)


def _build_result(
    runtime: StoryRuntimeState,
    scene_plan: ScenePlan,
    beat_plan: BeatPlan,
    gate_report_data: dict[str, Any],
    *,
    critical_foreshadowings: list[dict[str, Any]] | None,
    repair_attempts: int,
    gate_status: str,
) -> NarrativePrepareResult:
    state = runtime.state_data or {}
    compact = build_compact_narrative_context(
        runtime_state=state,
        scene_plan_data=scene_plan.plan_data or {},
        beat_plan_data=beat_plan.plan_data or {},
        gate_report_data=gate_report_data,
    )
    return NarrativePrepareResult(
        context=compact,
        scene_plan_id=scene_plan.id,
        beat_plan_id=beat_plan.id,
        injected_foreshadowing=collect_injected_foreshadowing(state, critical_foreshadowings),
        repair_attempts=repair_attempts,
        gate_status=gate_status,
    )


async def _chapter_book_id(db: AsyncSession, chapter_id: uuid.UUID) -> uuid.UUID:
    result = await db.execute(select(Chapter.book_id).where(Chapter.id == chapter_id))
    return result.scalar_one()
