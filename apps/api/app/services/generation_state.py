from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from webnovel_shared.schemas import (
    ChapterGenerationMeta,
    DiagnosisSnapshotMeta,
    PaceIssue,
    PaceMetrics,
)


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def coerce_generation_meta(raw: dict[str, Any] | None) -> ChapterGenerationMeta:
    return ChapterGenerationMeta.model_validate(raw or {})


def merge_generation_meta(
    raw: dict[str, Any] | None,
    *,
    phase: str | None = None,
    run_status: str | None = None,
    last_error: str | None = None,
    model_id: str | None = None,
    prompt_hash: str | None = None,
    token_usage: dict[str, Any] | None = None,
    consistency_auto_fixed: bool | None = None,
    consistency_issues: list[dict[str, Any]] | None = None,
    consistency_checked_at: str | None = None,
    pace_issues: list[dict[str, Any]] | None = None,
    pace_metrics: dict[str, Any] | None = None,
    pace_passed: bool | None = None,
    pace_auto_fixed: bool | None = None,
    pace_checked_at: str | None = None,
    pace_repair_attempts: int | None = None,
    rule_engine_version: str | None = None,
    last_regenerate_mode: str | None = None,
    last_user_feedback: str | None = None,
    diagnosis_snapshot: DiagnosisSnapshotMeta | dict[str, Any] | None = None,
    diagnosis_auto_fixed: bool | None = None,
    reference_synced_at: str | None = None,
    reference_summary_synced: bool | None = None,
    reference_outline_synced: bool | None = None,
    scene_plan_id: str | None = None,
    beat_plan_id: str | None = None,
    generation_run_id: str | None = None,
    nse_repair_attempts: int | None = None,
    narrative_state_version: str | None = None,
    narrative_state_mutation: dict[str, Any] | None = None,
    narrative_state_mutation_hash: str | None = None,
    narrative_state_mutation_applied: bool | None = None,
    narrative_state_mutation_applied_at: str | None = None,
    narrative_state_post_check: dict[str, Any] | None = None,
    graph_sync_failed: bool | None = None,
) -> dict[str, Any]:
    meta = coerce_generation_meta(raw)
    if phase is not None:
        meta.state.phase = phase
    if run_status is not None:
        meta.state.run_status = run_status
    if last_error is not None:
        meta.state.last_error = last_error
    if (
        phase is not None
        or run_status is not None
        or last_error is not None
        or consistency_checked_at is not None
        or pace_checked_at is not None
    ):
        meta.state.updated_at = consistency_checked_at or pace_checked_at or now_iso()
    if model_id is not None:
        meta.model_id = model_id
    if prompt_hash is not None:
        meta.prompt_hash = prompt_hash
    if token_usage is not None:
        meta.token_usage = token_usage
    if consistency_auto_fixed is not None:
        meta.consistency_auto_fixed = consistency_auto_fixed
    if consistency_issues is not None:
        meta.consistency_issues = consistency_issues
    if consistency_checked_at is not None:
        meta.consistency_checked_at = consistency_checked_at
    if pace_issues is not None:
        meta.pace_issues = [PaceIssue.model_validate(issue) for issue in pace_issues]
    if pace_metrics is not None:
        meta.pace_metrics = PaceMetrics.model_validate(pace_metrics)
    if pace_passed is not None:
        meta.pace_passed = pace_passed
    if pace_auto_fixed is not None:
        meta.pace_auto_fixed = pace_auto_fixed
    if pace_checked_at is not None:
        meta.pace_checked_at = pace_checked_at
    if pace_repair_attempts is not None:
        meta.pace_repair_attempts = pace_repair_attempts
    if rule_engine_version is not None:
        meta.rule_engine_version = rule_engine_version
    if last_regenerate_mode is not None:
        meta.last_regenerate_mode = last_regenerate_mode
    if last_user_feedback is not None:
        meta.last_user_feedback = last_user_feedback
    if diagnosis_snapshot is not None:
        if isinstance(diagnosis_snapshot, DiagnosisSnapshotMeta):
            meta.diagnosis_snapshot = diagnosis_snapshot
        else:
            meta.diagnosis_snapshot = DiagnosisSnapshotMeta.model_validate(diagnosis_snapshot)
    if diagnosis_auto_fixed is not None:
        meta.diagnosis_auto_fixed = diagnosis_auto_fixed
    if reference_synced_at is not None:
        meta.reference_synced_at = reference_synced_at
    if reference_summary_synced is not None:
        meta.reference_summary_synced = reference_summary_synced
    if reference_outline_synced is not None:
        meta.reference_outline_synced = reference_outline_synced
    if scene_plan_id is not None:
        meta.scene_plan_id = scene_plan_id
    if beat_plan_id is not None:
        meta.beat_plan_id = beat_plan_id
    if generation_run_id is not None:
        meta.generation_run_id = generation_run_id
    if nse_repair_attempts is not None:
        meta.nse_repair_attempts = nse_repair_attempts
    if narrative_state_version is not None:
        meta.narrative_state_version = narrative_state_version
    if narrative_state_mutation is not None:
        meta.narrative_state_mutation = narrative_state_mutation
    if narrative_state_mutation_hash is not None:
        meta.narrative_state_mutation_hash = narrative_state_mutation_hash
    if narrative_state_mutation_applied is not None:
        meta.narrative_state_mutation_applied = narrative_state_mutation_applied
    if narrative_state_mutation_applied_at is not None:
        meta.narrative_state_mutation_applied_at = narrative_state_mutation_applied_at
    if narrative_state_post_check is not None:
        meta.narrative_state_post_check = narrative_state_post_check
    if graph_sync_failed is not None:
        meta.graph_sync_failed = graph_sync_failed
    dumped = meta.model_dump(mode="json")
    if diagnosis_snapshot is not None and meta.diagnosis_snapshot is not None:
        dumped["diagnosis_snapshot"] = meta.diagnosis_snapshot.model_dump(mode="json")
    return dumped
