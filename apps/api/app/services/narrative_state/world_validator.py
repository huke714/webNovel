from __future__ import annotations

from typing import Any


def validate_world_rules(
    runtime_state: dict[str, Any],
    scene_plan: dict[str, Any],
    beat_plan: dict[str, Any],
) -> list[dict[str, Any]]:
    issues: list[dict[str, Any]] = []
    world = runtime_state.get("world") or {}
    text = _plan_text(scene_plan, beat_plan)
    for rule in world.get("forbidden_breaks") or []:
        rule_text = str(rule)
        keyword = _rule_keyword(rule_text)
        if keyword and keyword in text:
            issues.append(
                {
                    "severity": "block",
                    "category": "world.rule_break",
                    "message": f"Scene/Beat 触发世界观禁忌：{rule_text}",
                    "suggestion": "改写计划，或先在世界设定中建立例外条件",
                    "source": "deterministic",
                }
            )
    power_levels = [str(x) for x in world.get("power_levels") or []]
    if len(power_levels) >= 2:
        first = power_levels[0]
        last = power_levels[-1]
        if first and last and first in text and last in text and any(k in text for k in ("秒杀", "碾压", "轻易击败")):
            issues.append(
                {
                    "severity": "block",
                    "category": "world.power_level",
                    "message": f"战力跨度过大：{first} 直接碾压 {last}",
                    "suggestion": "增加外力、阵法、代价或阶段性铺垫",
                    "source": "deterministic",
                }
            )
    return issues


def validate_scene_beat_integrity(
    runtime_state: dict[str, Any],
    scene_plan: dict[str, Any],
    beat_plan: dict[str, Any],
) -> list[dict[str, Any]]:
    issues: list[dict[str, Any]] = []
    scene_ids = {str(s.get("scene_id") or "") for s in scene_plan.get("scenes") or []}
    beats = beat_plan.get("beats") or []
    beat_scene_ids = {str(b.get("scene_id") or "") for b in beats}
    missing = sorted(x for x in scene_ids if x and x not in beat_scene_ids)
    if missing:
        issues.append(
            {
                "severity": "block",
                "category": "beat.scene_coverage",
                "message": f"Beat Plan 未覆盖 Scene：{', '.join(missing)}",
                "suggestion": "重新生成 Beat Plan，确保每个 Scene 至少有一个 Beat",
                "source": "deterministic",
            }
        )
    known_names = {str(c.get("name") or "") for c in runtime_state.get("characters") or []}
    for scene in scene_plan.get("scenes") or []:
        for participant in scene.get("participants") or []:
            name = str(participant)
            if known_names and name and name not in known_names:
                issues.append(
                    {
                        "severity": "warn",
                        "category": "scene.unknown_participant",
                        "message": f"Scene 参与者「{name}」不在人物状态机中",
                        "suggestion": "先创建人物，或从参与者列表移除该名称",
                        "source": "deterministic",
                    }
                )
    if beats:
        indexes = [int(b.get("index") or 0) for b in beats]
        if indexes != sorted(indexes) or len(set(indexes)) != len(indexes):
            issues.append(
                {
                    "severity": "warn",
                    "category": "beat.order",
                    "message": "Beat index 不连续或存在重复，动作链可能跳跃",
                    "suggestion": "重新生成 Beat Plan 并保持 index 单调递增",
                    "source": "deterministic",
                }
            )
    return issues


def _plan_text(scene_plan: dict[str, Any], beat_plan: dict[str, Any]) -> str:
    scene_text = " ".join(
        str(scene.get(k) or "")
        for scene in scene_plan.get("scenes") or []
        for k in ("location", "goal", "conflict", "emotion_peak")
    )
    beat_text = " ".join(
        str(beat.get(k) or "")
        for beat in beat_plan.get("beats") or []
        for k in ("beat", "purpose")
    )
    return f"{scene_text} {beat_text}"


def _rule_keyword(rule: str) -> str:
    for marker in ("禁止", "不能", "不可", "不允许"):
        if marker in rule:
            return rule.split(marker, 1)[-1].strip(" ：:，,。.")
    return ""
