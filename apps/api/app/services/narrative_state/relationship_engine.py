from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Character, CharacterRelationshipState
from webnovel_shared.schemas import CharacterGraphData

ROMANCE_STAGES = ["陌生", "试探", "合作", "暧昧", "爱恋", "生死相依"]
DYNAMIC_RELATION_FIELDS = {
    "trust",
    "intimacy",
    "hostility",
    "stage",
    "last_major_event",
    "allowed_actions",
    "forbidden_actions",
    "mutation_history",
}


def _stage_for_relation(relation_type: str, strength: int) -> str:
    if relation_type == "emotion":
        if strength >= 8:
            return "爱恋"
        if strength >= 6:
            return "暧昧"
        return "试探"
    if relation_type == "enemy":
        return "敌对"
    if relation_type == "mentor":
        return "师承"
    return "合作" if strength >= 6 else "陌生"


def _relationship_payload(edge: Any, name_by_id: dict[str, str]) -> dict[str, Any]:
    strength = max(1, min(10, int(getattr(edge, "strength", 5) or 5)))
    relation_type = getattr(edge, "relationType", "") or "unknown"
    trust = 50 + (strength - 5) * 8
    intimacy = 20 + (strength - 5) * 9 if relation_type == "emotion" else 10 + strength * 3
    hostility = 20 + strength * 7 if relation_type == "enemy" else max(0, 45 - strength * 4)
    stage = _stage_for_relation(relation_type, strength)
    forbidden = ["深情拥抱", "生死托付"] if stage in {"陌生", "试探", "敌对"} else []
    return {
        "source": name_by_id.get(str(edge.source), str(edge.source)),
        "target": name_by_id.get(str(edge.target), str(edge.target)),
        "relation_type": relation_type,
        "relation": getattr(edge, "relation", "") or "相关",
        "trust": max(0, min(100, trust)),
        "intimacy": max(0, min(100, intimacy)),
        "hostility": max(0, min(100, hostility)),
        "public_relation": getattr(edge, "relation", "") or "相关",
        "real_relation": getattr(edge, "relation", "") or "相关",
        "stage": stage,
        "last_major_event": getattr(edge, "evidence", "") or "",
        "allowed_actions": ["试探", "合作", "交锋"] if stage != "敌对" else ["对峙", "试探", "设局"],
        "forbidden_actions": forbidden,
    }


def _merge_graph_payload_with_existing(
    graph_payload: dict[str, Any],
    existing: dict[str, Any] | None,
) -> dict[str, Any]:
    """Keep graph identity fresh while preserving state mutated by chapters."""
    if not existing:
        return graph_payload
    merged = dict(graph_payload)
    for key in DYNAMIC_RELATION_FIELDS:
        if key in existing:
            merged[key] = existing[key]
    merged["public_relation"] = graph_payload.get("public_relation") or existing.get("public_relation", "")
    merged["real_relation"] = existing.get("real_relation") or graph_payload.get("real_relation", "")
    return merged


async def sync_relationship_states(
    db: AsyncSession,
    book_id: uuid.UUID,
    characters: list[Character],
    graph: CharacterGraphData | None,
) -> list[CharacterRelationshipState]:
    if not graph:
        return []
    name_by_id = {str(c.id): c.name for c in characters}
    valid_ids = {str(c.id) for c in characters}
    states: list[CharacterRelationshipState] = []
    for edge in graph.edges:
        relation_key = f"{edge.source}:{edge.target}"
        source_id = uuid.UUID(str(edge.source)) if str(edge.source) in valid_ids else None
        target_id = uuid.UUID(str(edge.target)) if str(edge.target) in valid_ids else None
        result = await db.execute(
            select(CharacterRelationshipState).where(
                CharacterRelationshipState.book_id == book_id,
                CharacterRelationshipState.relation_key == relation_key,
            )
        )
        state = result.scalar_one_or_none()
        if not state:
            state = CharacterRelationshipState(
                book_id=book_id,
                source_character_id=source_id,
                target_character_id=target_id,
                relation_key=relation_key,
                relation_data={},
            )
            db.add(state)
        state.relation_data = _merge_graph_payload_with_existing(
            _relationship_payload(edge, name_by_id),
            state.relation_data,
        )
        states.append(state)
    await db.flush()
    return states


def apply_relationship_mutation(
    relation_data: dict[str, Any],
    update: dict[str, Any],
) -> dict[str, Any]:
    data = dict(relation_data or {})
    for field in ("trust", "intimacy", "hostility"):
        delta = update.get(f"{field}_delta")
        if isinstance(delta, (int, float)):
            data[field] = max(0, min(100, int(data.get(field, 50)) + int(delta)))
    if update.get("stage"):
        data["stage"] = _bounded_stage(str(data.get("stage") or ""), str(update["stage"]))
    if update.get("reason"):
        data["last_major_event"] = update["reason"]
    history = list(data.get("mutation_history") or [])
    history.append(
        {
            "trust_delta": update.get("trust_delta", 0),
            "intimacy_delta": update.get("intimacy_delta", 0),
            "hostility_delta": update.get("hostility_delta", 0),
            "stage": update.get("stage", ""),
            "reason": update.get("reason", ""),
        }
    )
    data["mutation_history"] = history[-20:]
    return data


def _bounded_stage(current: str, target: str) -> str:
    if current not in ROMANCE_STAGES or target not in ROMANCE_STAGES:
        return target
    current_idx = ROMANCE_STAGES.index(current)
    target_idx = ROMANCE_STAGES.index(target)
    if target_idx > current_idx + 1:
        return ROMANCE_STAGES[current_idx + 1]
    return target


def validate_relationship_actions(
    runtime_state: dict[str, Any],
    scene_plan: dict[str, Any],
) -> list[dict[str, Any]]:
    issues: list[dict[str, Any]] = []
    relationships = runtime_state.get("relationships") or []
    for scene in scene_plan.get("scenes") or []:
        text = " ".join(str(scene.get(k) or "") for k in ("goal", "conflict", "emotion_peak"))
        participants = set(str(p) for p in scene.get("participants") or [])
        for rel in relationships:
            source = str(rel.get("source") or "")
            target = str(rel.get("target") or "")
            if source not in participants or target not in participants:
                continue
            for action in rel.get("forbidden_actions") or []:
                if str(action) and str(action) in text:
                    issues.append(
                        {
                            "severity": "block",
                            "category": "relationship.forbidden_action",
                            "message": f"{source} 与 {target} 当前关系阶段禁止「{action}」",
                            "suggestion": "先推进 trust/intimacy 或调整该 Scene 行为",
                            "source": "deterministic",
                        }
                    )
            if int(rel.get("intimacy") or 0) < 30 and any(k in text for k in ("亲吻", "拥吻", "深情拥抱")):
                issues.append(
                    {
                        "severity": "block",
                        "category": "relationship.intimacy_gate",
                        "message": f"{source} 与 {target} 亲密度不足，禁止直接亲密行为",
                        "suggestion": "增加试探、合作、保护等关系铺垫",
                        "source": "deterministic",
                    }
                )
    return issues
