"""Convert legacy pace/consistency issues to unified diagnosis issues."""

from __future__ import annotations

import hashlib
import re
from typing import Any

from webnovel_shared.schemas import (
    ConsistencyIssue,
    DiagnosisInsight,
    DiagnosisIssue,
    DiagnosisMetrics,
    DiagnosisSnapshotMeta,
    PaceIssue,
    PaceMetrics,
)

DIAGNOSIS_VERSION = "diagnosis-v1"

PACE_DIMENSION: dict[str, str] = {
    "empty_content": "plot",
    "missing_progress": "plot",
    "missing_conflict": "conflict",
    "weak_hook": "hook",
    "low_shuangdian_density": "payoff",
    "low_dialogue_ratio": "style",
    "environment_overflow": "style",
    "inner_monologue_overflow": "style",
    "emotional_flatline": "pacing",
    "forbidden_hit": "style",
    "missing_twist": "plot",
    "missing_stage_climax": "conflict",
    "missing_cycle_shuangdian": "payoff",
}

CONSISTENCY_DIMENSION: dict[str, str] = {
    "world": "world",
    "worldview": "world",
    "character": "character",
    "name": "character",
    "name_confusion": "character",
    "relation": "character",
    "relation_confusion": "character",
    "timeline": "timeline",
    "logic": "continuity",
    "scene_repeat": "continuity",
    "continuity": "continuity",
    "foreshadowing": "continuity",
}

PACE_PRIORITY: dict[str, int] = {
    "empty_content": 5,
    "missing_progress": 15,
    "missing_conflict": 18,
    "missing_twist": 20,
    "weak_hook": 35,
    "low_shuangdian_density": 40,
    "forbidden_hit": 45,
    "emotional_flatline": 50,
    "low_dialogue_ratio": 55,
    "environment_overflow": 60,
    "inner_monologue_overflow": 62,
    "missing_stage_climax": 38,
    "missing_cycle_shuangdian": 42,
}

CONSISTENCY_PRIORITY: dict[str, int] = {
    "name_confusion": 8,
    "relation_confusion": 10,
    "timeline": 12,
    "world": 14,
    "character": 16,
    "scene_repeat": 30,
    "logic": 32,
}


def normalize_severity(raw: str) -> str:
    s = (raw or "warning").lower()
    if s in ("block", "error"):
        return "error"
    if s in ("warn", "warning"):
        return "warning"
    return "info"


def legacy_severity(raw: str) -> str:
    s = normalize_severity(raw)
    if s == "error":
        return "block"
    if s == "warning":
        return "warn"
    return "info"


def content_hash(text: str) -> str:
    normalized = re.sub(r"\s+", "", (text or "").strip())
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()[:16]


def issue_stable_id(rule_id: str, message: str, span_hint: str = "") -> str:
    raw = f"{rule_id}|{message[:80]}|{span_hint[:40]}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:12]


def pace_to_diagnosis(issue: PaceIssue) -> DiagnosisIssue:
    category = issue.category or "unknown"
    rule_id = f"pace.{category}"
    dimension = PACE_DIMENSION.get(category, "plot")
    severity = normalize_severity(issue.severity)
    return DiagnosisIssue(
        id=issue_stable_id(rule_id, issue.message, issue.span_hint),
        rule_id=rule_id,
        dimension=dimension,
        severity=severity,
        category=category,
        message=issue.message,
        suggestion=issue.suggestion or "",
        span_hint=issue.span_hint or "",
        source="deterministic",
        priority=PACE_PRIORITY.get(category, 50),
        fixable=True,
    )


def consistency_to_diagnosis(issue: ConsistencyIssue) -> DiagnosisIssue:
    category = issue.category or "logic"
    rule_id = f"consistency.{category}"
    dimension = CONSISTENCY_DIMENSION.get(category, "continuity")
    severity = normalize_severity(issue.severity)
    return DiagnosisIssue(
        id=issue_stable_id(rule_id, issue.message, issue.span_hint),
        rule_id=rule_id,
        dimension=dimension,
        severity=severity,
        category=category,
        message=issue.message,
        suggestion="",
        span_hint=issue.span_hint or "",
        source="llm",
        priority=CONSISTENCY_PRIORITY.get(category, 25),
        fixable=True,
    )


def diagnosis_to_pace(issue: DiagnosisIssue) -> PaceIssue:
    category = issue.category or issue.rule_id.split(".")[-1]
    return PaceIssue(
        severity=legacy_severity(issue.severity),
        category=category,
        message=issue.message,
        suggestion=issue.suggestion,
        span_hint=issue.span_hint,
    )


def diagnosis_to_consistency(issue: DiagnosisIssue) -> ConsistencyIssue:
    category = issue.category or issue.rule_id.split(".")[-1]
    return ConsistencyIssue(
        severity=legacy_severity(issue.severity),
        category=category,
        message=issue.message,
        span_hint=issue.span_hint,
    )


def pace_metrics_to_diagnosis(metrics: PaceMetrics) -> DiagnosisMetrics:
    return DiagnosisMetrics(
        word_count=metrics.word_count,
        dialogue_ratio=metrics.dialogue_ratio,
        environment_ratio=metrics.environment_ratio,
        inner_monologue_ratio=metrics.inner_monologue_ratio,
        conflict_hits=metrics.conflict_hits,
        hook_hits=metrics.hook_hits,
        shuangdian_hits=metrics.shuangdian_hits,
        longest_flat_segment=metrics.longest_flat_segment,
        rule_score=metrics.rule_score,
        dimension_scores={},
    )


def merge_issues(*groups: list[DiagnosisIssue]) -> list[DiagnosisIssue]:
    by_id: dict[str, DiagnosisIssue] = {}
    severity_rank = {"error": 0, "warning": 1, "info": 2}
    for group in groups:
        for issue in group:
            existing = by_id.get(issue.id)
            if not existing:
                by_id[issue.id] = issue
                continue
            if severity_rank.get(issue.severity, 9) < severity_rank.get(existing.severity, 9):
                by_id[issue.id] = issue
    merged = list(by_id.values())
    merged.sort(
        key=lambda i: (
            severity_rank.get(i.severity, 9),
            i.priority,
            i.rule_id,
        )
    )
    return merged


def compute_health_score(issues: list[DiagnosisIssue]) -> float:
    score = 100.0
    for issue in issues:
        if issue.severity == "error":
            score -= 15
        elif issue.severity == "warning":
            score -= 5
        else:
            score -= 1
    return max(0.0, round(score, 1))


def has_blocking(issues: list[DiagnosisIssue]) -> bool:
    return any(i.severity == "error" for i in issues)


def build_summary(issues: list[DiagnosisIssue], score: float) -> str:
    if not issues:
        return "本章诊断通过，未发现需要处理的问题。"
    errors = sum(1 for i in issues if i.severity == "error")
    warnings = sum(1 for i in issues if i.severity == "warning")
    parts = [f"健康分 {score:.0f}"]
    if errors:
        parts.append(f"{errors} 项必须修复")
    if warnings:
        parts.append(f"{warnings} 项建议优化")
    return "，".join(parts) + "。"


def split_legacy_issues(
    issues: list[DiagnosisIssue],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    consistency: list[dict[str, Any]] = []
    pace: list[dict[str, Any]] = []
    for issue in issues:
        if issue.source == "llm" or issue.rule_id.startswith("consistency."):
            consistency.append(diagnosis_to_consistency(issue).model_dump())
        else:
            pace.append(diagnosis_to_pace(issue).model_dump())
    return consistency, pace


def snapshot_from_run(
    issues: list[DiagnosisIssue],
    metrics: DiagnosisMetrics,
    *,
    text: str,
    checked_at: str,
    auto_fixed: bool = False,
    repair_attempts: int = 0,
    insights: list | None = None,
    rule_pack_id: str = "",
    rule_pack_label: str = "",
    rule_pack_ids: list[str] | None = None,
) -> DiagnosisSnapshotMeta:
    score = compute_health_score(issues)
    passed = not has_blocking(issues)
    insight_models: list[DiagnosisInsight] = []
    for raw in insights or []:
        if isinstance(raw, DiagnosisInsight):
            insight_models.append(raw)
        elif hasattr(raw, "model_dump"):
            insight_models.append(DiagnosisInsight.model_validate(raw.model_dump()))
        elif isinstance(raw, dict):
            insight_models.append(DiagnosisInsight.model_validate(raw))
    return DiagnosisSnapshotMeta(
        version=DIAGNOSIS_VERSION,
        issues=issues,
        metrics=metrics,
        insights=insight_models,
        score=score,
        passed=passed,
        has_blocking=not passed,
        checked_at=checked_at,
        content_hash=content_hash(text),
        summary=build_summary(issues, score),
        auto_fixed=auto_fixed,
        repair_attempts=repair_attempts,
        rule_pack_id=rule_pack_id,
        rule_pack_label=rule_pack_label,
        rule_pack_ids=list(rule_pack_ids or []),
    )


def issues_from_meta(meta: dict[str, Any] | None) -> list[DiagnosisIssue]:
    if not isinstance(meta, dict):
        return []
    snap = meta.get("diagnosis_snapshot")
    if isinstance(snap, dict) and snap.get("issues"):
        try:
            return [DiagnosisIssue.model_validate(i) for i in snap["issues"]]
        except Exception:
            pass
    out: list[DiagnosisIssue] = []
    for raw in meta.get("pace_issues") or []:
        if isinstance(raw, dict):
            try:
                out.append(pace_to_diagnosis(PaceIssue.model_validate(raw)))
            except Exception:
                pass
    for raw in meta.get("consistency_issues") or []:
        if isinstance(raw, dict):
            try:
                out.append(consistency_to_diagnosis(ConsistencyIssue.model_validate(raw)))
            except Exception:
                pass
    return merge_issues(out)
