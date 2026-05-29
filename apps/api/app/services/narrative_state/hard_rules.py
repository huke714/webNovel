"""Deterministic consistency rules (no LLM)."""

from __future__ import annotations

from typing import Any

from app.services.narrative_state.arc_engine import validate_arc_rhythm
from app.services.narrative_state.character_machine import validate_character_behavior
from app.services.narrative_state.narrative_engine_config import gate_escalation_rules, timeline_blocking_enabled
from app.services.narrative_state.relationship_engine import validate_relationship_actions
from app.services.narrative_state.timeline_engine import validate_timeline
from app.services.narrative_state.world_validator import validate_scene_beat_integrity, validate_world_rules

SOURCE = "hard"


def _issue(
    *,
    severity: str,
    category: str,
    message: str,
    suggestion: str = "",
) -> dict[str, Any]:
    return {
        "severity": severity,
        "category": category,
        "message": message,
        "suggestion": suggestion,
        "source": SOURCE,
    }


def _relationship_hostile_issues(
    runtime_state: dict[str, Any],
    scene_plan: dict[str, Any],
) -> list[dict[str, Any]]:
    issues: list[dict[str, Any]] = []
    rels = runtime_state.get("relationships") or []
    hostile_pairs = {
        tuple(sorted([r.get("source", ""), r.get("target", "")]))
        for r in rels
        if int(r.get("hostility") or 0) >= 75
    }
    for scene in scene_plan.get("scenes") or []:
        participants = [str(p) for p in scene.get("participants") or []]
        for idx, left in enumerate(participants):
            for right in participants[idx + 1 :]:
                if tuple(sorted([left, right])) in hostile_pairs and "合作" in str(scene.get("goal", "")):
                    issues.append(
                        _issue(
                            severity="warn",
                            category="relationship.hostile_collaboration",
                            message=f"{left} 与 {right} 敌意较高，本场景合作需要铺垫",
                            suggestion="增加利益交换、第三方压力或试探节拍",
                        )
                    )
    return issues


def _protagonist_presence_issues(
    runtime_state: dict[str, Any],
    scene_plan: dict[str, Any],
) -> list[dict[str, Any]]:
    protagonist = (runtime_state.get("book") or {}).get("protagonist_name") or ""
    if not protagonist:
        return []
    scenes = scene_plan.get("scenes") or []
    if not scenes:
        return []
    missing = [
        s.get("scene_id") or f"scene_{i}"
        for i, s in enumerate(scenes, start=1)
        if protagonist not in (s.get("participants") or [])
    ]
    if len(missing) == len(scenes):
        return [
            _issue(
                severity="block",
                category="character.protagonist_absent",
                message=f"主角「{protagonist}」未出现在任何 Scene 的 participants 中",
                suggestion="在至少一场戏中将主角列入 participants",
            )
        ]
    return []


def _timeline_index_issues(scene_plan: dict[str, Any], beat_plan: dict[str, Any]) -> list[dict[str, Any]]:
    issues: list[dict[str, Any]] = []
    prev_scene_idx: int | None = None
    for scene in scene_plan.get("scenes") or []:
        sid = scene.get("scene_id") or "?"
        if scene.get("timeline_index") is None:
            issues.append(
                _issue(
                    severity="block",
                    category="timeline.scene_index_missing",
                    message=f"Scene [{sid}] 缺少 timeline_index",
                    suggestion="为场景补充时间线索引",
                )
            )
        else:
            idx = int(scene["timeline_index"])
            if prev_scene_idx is not None and idx < prev_scene_idx:
                issues.append(
                    _issue(
                        severity="block",
                        category="timeline.scene_index_non_monotonic",
                        message=f"Scene [{sid}] timeline_index={idx} 早于上一场",
                        suggestion="保证场景时间索引单调递增",
                    )
                )
            prev_scene_idx = idx
    prev_beat_idx: int | None = None
    for beat in beat_plan.get("beats") or []:
        if beat.get("timeline_index") is None:
            issues.append(
                _issue(
                    severity="block",
                    category="timeline.beat_index_missing",
                    message=f"Beat #{beat.get('index') or '?'} 缺少 timeline_index",
                    suggestion="为节拍绑定 timeline_index",
                )
            )
        else:
            bidx = int(beat["timeline_index"])
            if prev_beat_idx is not None and bidx < prev_beat_idx:
                issues.append(
                    _issue(
                        severity="block",
                        category="timeline.beat_index_non_monotonic",
                        message=f"Beat #{beat.get('index') or '?'} timeline_index 非单调",
                        suggestion="调整节拍时间索引",
                    )
                )
            prev_beat_idx = bidx
    return issues


def apply_gate_escalation(
    issues: list[dict[str, Any]],
    book_metadata: dict[str, Any] | None,
) -> list[dict[str, Any]]:
    escalate = gate_escalation_rules(book_metadata)
    if not escalate:
        return issues
    out: list[dict[str, Any]] = []
    for item in issues:
        cat = str(item.get("category") or "")
        if item.get("severity") == "warn" and cat in escalate:
            out.append({**item, "severity": "block", "escalated_from": "warn"})
        else:
            out.append(item)
    return out


def apply_timeline_blocking(
    issues: list[dict[str, Any]],
    book_metadata: dict[str, Any] | None,
) -> list[dict[str, Any]]:
    if timeline_blocking_enabled(book_metadata):
        return issues
    out: list[dict[str, Any]] = []
    for item in issues:
        if item.get("category", "").startswith("timeline.") and item.get("severity") == "block":
            out.append({**item, "severity": "warn"})
        else:
            out.append(item)
    return out


def run_hard_rules(
    runtime_state: dict[str, Any],
    scene_plan: dict[str, Any],
    beat_plan: dict[str, Any],
    *,
    book_metadata: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    issues: list[dict[str, Any]] = []
    issues.extend(validate_timeline(scene_plan, runtime_state.get("timeline") or {}))
    issues.extend(validate_character_behavior(runtime_state, scene_plan))
    issues.extend(validate_relationship_actions(runtime_state, scene_plan))
    issues.extend(validate_arc_rhythm(runtime_state, scene_plan))
    issues.extend(validate_world_rules(runtime_state, scene_plan, beat_plan))
    issues.extend(validate_scene_beat_integrity(runtime_state, scene_plan, beat_plan))
    issues.extend(_relationship_hostile_issues(runtime_state, scene_plan))
    issues.extend(_protagonist_presence_issues(runtime_state, scene_plan))
    issues.extend(_timeline_index_issues(scene_plan, beat_plan))

    for item in issues:
        item.setdefault("source", SOURCE)

    if not (scene_plan.get("scenes") or []):
        issues.append(
            _issue(
                severity="block",
                category="scene.empty",
                message="Scene Plan 为空",
                suggestion="重新生成 Scene Plan",
            )
        )
    if not (beat_plan.get("beats") or []):
        issues.append(
            _issue(
                severity="block",
                category="beat.empty",
                message="Beat Plan 为空，无法保证动作链连续",
                suggestion="重新生成 Beat Plan",
            )
        )

    issues = apply_timeline_blocking(issues, book_metadata)
    issues = apply_gate_escalation(issues, book_metadata)
    return issues


def has_hard_block(issues: list[dict[str, Any]]) -> bool:
    return any(i.get("severity") == "block" and i.get("source") == SOURCE for i in issues)


def build_repair_hints(issues: list[dict[str, Any]]) -> list[dict[str, str]]:
    hints: list[dict[str, str]] = []
    categories = {str(i.get("category") or "") for i in issues if i.get("severity") == "block"}
    if any(c.startswith("scene.") or c.startswith("beat.") or "timeline" in c for c in categories):
        hints.append({"action": "replan_scene", "label": "重规划 Scene Plan"})
        hints.append({"action": "replan_beat", "label": "重规划 Beat Plan"})
    if any(c.startswith("character.") or c.startswith("relationship.") for c in categories):
        hints.append({"action": "rebuild_runtime", "label": "重建 Runtime 快照"})
    if not hints:
        hints.append({"action": "replan_scene", "label": "重规划 Scene/Beat"})
    return hints
