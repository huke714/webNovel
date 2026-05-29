from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Book, Chapter, Character, CharacterState, CharacterStateMachine


DEFAULT_TRANSITIONS = [
    {"from": "怀疑", "to": "试探", "requires": ["出现可验证线索"]},
    {"from": "试探", "to": "合作", "requires": ["共同利益", "一次低风险协作"]},
    {"from": "合作", "to": "信任", "requires": ["付出代价", "保护对方利益"]},
    {"from": "敌对", "to": "缓和", "requires": ["冲突收益降低", "第三方压力"]},
]

EMOTION_OPPOSITES = {
    "崩溃": {"轻松", "搞笑", "甜蜜"},
    "恐惧": {"轻松", "暧昧"},
    "仇恨": {"深情", "告白", "亲吻"},
    "愤怒": {"撒娇", "无条件信任"},
}


def _score_tags(tags: list[str]) -> dict[str, int]:
    blob = " ".join(tags)
    return {
        "rational": 80 if any(k in blob for k in ("冷静", "理智", "谋略", "权谋")) else 55,
        "greed": 65 if any(k in blob for k in ("贪", "野心", "逐利")) else 25,
        "kindness": 70 if any(k in blob for k in ("善", "温柔", "仁")) else 45,
        "pride": 78 if any(k in blob for k in ("高傲", "骄傲", "自尊")) else 50,
    }


def default_machine_state(character: Character) -> dict[str, Any]:
    goals = [g.strip() for g in (character.goals or "").replace("；", ";").split(";") if g.strip()]
    weaknesses = [w.strip() for w in (character.weaknesses or "").replace("；", ";").split(";") if w.strip()]
    return {
        "character_id": str(character.id),
        "name": character.name,
        "core_personality": _score_tags(list(character.personality_tags or [])),
        "emotion_state": {"anger": 10, "fear": 10, "love": 10, "hatred": 10},
        "motivation": goals[:5],
        "current_goal": goals[0] if goals else character.goals or "",
        "hidden_goal": "",
        "relationship_states": {},
        "forbidden_behaviors": weaknesses[:5],
        "stage": "稳定",
    }


async def ensure_character_machines(
    db: AsyncSession,
    book: Book,
    characters: list[Character],
) -> list[CharacterStateMachine]:
    machines: list[CharacterStateMachine] = []
    for character in characters:
        result = await db.execute(
            select(CharacterStateMachine).where(
                CharacterStateMachine.book_id == book.id,
                CharacterStateMachine.character_id == character.id,
            )
        )
        machine = result.scalar_one_or_none()
        if not machine:
            stmt = (
                insert(CharacterStateMachine)
                .values(
                    book_id=book.id,
                    character_id=character.id,
                    state_data=default_machine_state(character),
                    transition_rules=list(DEFAULT_TRANSITIONS),
                )
                .on_conflict_do_nothing(
                    index_elements=["book_id", "character_id"]
                )
            )
            await db.execute(stmt)
            result = await db.execute(
                select(CharacterStateMachine).where(
                    CharacterStateMachine.book_id == book.id,
                    CharacterStateMachine.character_id == character.id,
                )
            )
            machine = result.scalar_one()
        machines.append(machine)
    return machines


async def apply_character_update(
    db: AsyncSession,
    book_id: uuid.UUID,
    character_id: uuid.UUID,
    changes: dict[str, Any],
) -> CharacterStateMachine | None:
    result = await db.execute(
        select(CharacterStateMachine).where(
            CharacterStateMachine.book_id == book_id,
            CharacterStateMachine.character_id == character_id,
        )
    )
    machine = result.scalar_one_or_none()
    if not machine:
        return None
    data = dict(machine.state_data or {})
    for key, value in changes.items():
        if isinstance(value, dict) and isinstance(data.get(key), dict):
            merged = dict(data[key])
            merged.update(value)
            data[key] = merged
        elif value not in (None, "", [], {}):
            data[key] = value
    machine.state_data = data
    await db.flush()
    return machine


async def latest_character_states(
    db: AsyncSession,
    characters: list[Character],
    *,
    through_order: int | None = None,
) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for character in characters:
        query = (
            select(CharacterState)
            .join(Chapter, Chapter.id == CharacterState.chapter_id)
            .where(CharacterState.character_id == character.id)
        )
        if through_order is not None:
            query = query.where(Chapter.order_index <= through_order)
        result = await db.execute(
            query.order_by(Chapter.order_index.desc(), Chapter.updated_at.desc(), CharacterState.id.desc()).limit(1)
        )
        state = result.scalar_one_or_none()
        out[str(character.id)] = state.state_data if state else {}
    return out


def validate_character_behavior(
    runtime_state: dict[str, Any],
    scene_plan: dict[str, Any],
) -> list[dict[str, Any]]:
    issues: list[dict[str, Any]] = []
    machines = {c.get("name"): c.get("machine") or {} for c in runtime_state.get("characters") or []}
    for scene in scene_plan.get("scenes") or []:
        text = " ".join(
            str(scene.get(k) or "")
            for k in ("goal", "conflict", "emotion_peak")
        )
        participants = [str(p) for p in scene.get("participants") or []]
        for name in participants:
            machine = machines.get(name) or {}
            forbidden = [str(v) for v in machine.get("forbidden_behaviors") or []]
            for action in forbidden:
                if action and action in text:
                    issues.append(
                        {
                            "severity": "block",
                            "category": "character.forbidden_behavior",
                            "message": f"{name} 的当前状态禁止「{action}」，但 Scene 计划包含该行为",
                            "suggestion": "调整 Scene/Beat，或先安排足够状态转移铺垫",
                            "source": "deterministic",
                        }
                    )
            emotion_state = machine.get("emotion_state") or {}
            dominant = max(emotion_state, key=emotion_state.get) if emotion_state else ""
            for prior, opposites in EMOTION_OPPOSITES.items():
                if (dominant == prior or prior in text) and any(o in text for o in opposites):
                    issues.append(
                        {
                            "severity": "warn",
                            "category": "character.emotion_continuity",
                            "message": f"{name} 的情绪从「{prior}」跳到相反情绪，缺少过渡",
                            "suggestion": "增加承接节拍，降低情绪跳变幅度",
                            "source": "deterministic",
                        }
                    )
    return issues
