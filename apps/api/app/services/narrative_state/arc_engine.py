from __future__ import annotations

import re
import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Book, Chapter, StoryArcState


DEFAULT_ARCS = [
    ("main", "主线"),
    ("growth", "成长线"),
    ("relationship", "关系线"),
    ("foreshadow", "伏笔线"),
]


def _slug(text: str, fallback: str) -> str:
    raw = re.sub(r"\W+", "_", text.strip().lower()).strip("_")
    return raw[:80] or fallback


def _arc_defaults(arc_key: str, arc_name: str, chapter_count: int = 0) -> dict[str, Any]:
    return {
        "arc_name": arc_name,
        "stage": "开端",
        "tension": 35,
        "reward_density": 0.45,
        "next_payoff": "",
        "chapters_to_payoff": 3 if chapter_count < 30 else 5,
        "last_advanced_chapter": 0,
        "last_payoff_chapter": 0,
        "payoff_cooldown": 0,
        "dependencies": [],
        "reward_window": 3,
        "arc_key": arc_key,
        "milestones": [],
    }


async def ensure_arc_states(db: AsyncSession, book: Book) -> list[StoryArcState]:
    meta = book.metadata_ or {}
    configured = meta.get("story_arcs")
    arc_pairs: list[tuple[str, str]] = []
    if isinstance(configured, list):
        for index, item in enumerate(configured):
            if isinstance(item, dict):
                name = str(item.get("arc_name") or item.get("name") or f"剧情弧{index + 1}")
            else:
                name = str(item)
            arc_pairs.append((_slug(name, f"arc_{index + 1}"), name))
    if not arc_pairs:
        arc_pairs = list(DEFAULT_ARCS)

    states: list[StoryArcState] = []
    chapter_count = int(meta.get("target_chapter_count") or 0)
    for key, name in arc_pairs:
        result = await db.execute(
            select(StoryArcState).where(StoryArcState.book_id == book.id, StoryArcState.arc_key == key)
        )
        state = result.scalar_one_or_none()
        if not state:
            state = StoryArcState(
                book_id=book.id,
                arc_key=key,
                arc_name=name,
                arc_data=_arc_defaults(key, name, chapter_count),
            )
            db.add(state)
            await db.flush()
        states.append(state)
    return states


def arc_recommendations(arc_states: list[StoryArcState]) -> list[dict[str, Any]]:
    recs = []
    for state in arc_states:
        data = state.arc_data or {}
        if int(data.get("chapters_to_payoff") or 0) <= 1:
            recs.append(
                {
                    "arc_key": state.arc_key,
                    "arc_name": state.arc_name,
                    "action": "payoff_or_escalate",
                    "reason": "该剧情弧接近兑现节点，适合安排爆点或阶段性收益",
                }
            )
    return recs


def validate_arc_rhythm(
    runtime_state: dict[str, Any],
    scene_plan: dict[str, Any],
) -> list[dict[str, Any]]:
    issues: list[dict[str, Any]] = []
    arcs = runtime_state.get("arcs") or []
    text = " ".join(
        str(scene.get(k) or "")
        for scene in scene_plan.get("scenes") or []
        for k in ("goal", "conflict", "emotion_peak")
    )
    climax_hits = sum(1 for k in ("爆点", "高潮", "反杀", "兑现", "当众打脸") if k in text)
    hot_arcs = [a for a in arcs if int(a.get("tension") or 0) >= 85]
    if climax_hits >= 2 and hot_arcs:
        issues.append(
            {
                "severity": "warn",
                "category": "arc.reward_density",
                "message": "当前剧情弧张力已高，Scene 仍包含多个高潮/兑现信号，可能连续高潮",
                "suggestion": "降低本章兑现密度，改为压迫、铺垫或阶段性信息增量",
                "source": "deterministic",
            }
        )
    stalled = [a for a in arcs if int(a.get("chapters_to_payoff") or 0) >= 8 and int(a.get("last_advanced_chapter") or 0) == 0]
    if stalled:
        issues.append(
            {
                "severity": "warn",
                "category": "arc.long_term_progress",
                "message": "存在长期未推进的剧情弧，300章结构可能失速",
                "suggestion": "在 Scene Plan 中加入至少一个主线/成长线信息增量",
                "source": "deterministic",
            }
        )
    cooling = [a for a in arcs if int(a.get("payoff_cooldown") or 0) > 0]
    if climax_hits and cooling:
        issues.append(
            {
                "severity": "warn",
                "category": "arc.payoff_cooldown",
                "message": "存在刚兑现的剧情弧，本章再次爆点可能削弱节奏层次",
                "suggestion": "改为后果扩散、信息增量或关系变化",
                "source": "deterministic",
            }
        )
    chapter_order = int((runtime_state.get("chapter") or {}).get("order_index") or 0)
    for arc in arcs:
        arc_name = arc.get("arc_name") or arc.get("name") or "弧"
        for milestone in arc.get("milestones") or []:
            if not isinstance(milestone, dict):
                continue
            required = milestone.get("required_before_chapter_n")
            if required is None:
                continue
            if chapter_order >= int(required) and not milestone.get("completed"):
                issues.append(
                    {
                        "severity": "warn",
                        "category": "arc.milestone_overdue",
                        "message": f"剧情弧「{arc_name}」里程碑「{milestone.get('name') or milestone.get('id') or ''}」应在第 {required} 章前完成",
                        "suggestion": "在 Scene Plan 中安排兑现或更新里程碑状态",
                        "source": "deterministic",
                    }
                )
    return issues


async def apply_arc_updates(
    db: AsyncSession,
    book_id: uuid.UUID,
    chapter: Chapter,
    updates: list[dict[str, Any]],
) -> list[StoryArcState]:
    existing = await db.execute(select(StoryArcState).where(StoryArcState.book_id == book_id))
    by_key = {s.arc_key: s for s in existing.scalars().all()}
    touched: list[StoryArcState] = []
    for update in updates:
        key = str(update.get("arc_key") or "main")
        state = by_key.get(key)
        if not state:
            state = StoryArcState(
                book_id=book_id,
                arc_key=key,
                arc_name=str(update.get("arc_name") or key),
                arc_data=_arc_defaults(key, str(update.get("arc_name") or key)),
            )
            db.add(state)
        data = dict(state.arc_data or {})
        for field in ("tension", "chapters_to_payoff"):
            delta = update.get(f"{field}_delta")
            if isinstance(delta, (int, float)):
                data[field] = int(data.get(field, 0)) + int(delta)
        if update.get("next_payoff"):
            data["next_payoff"] = update["next_payoff"]
        if update.get("stage"):
            data["stage"] = str(update["stage"])
        if update.get("dependencies"):
            data["dependencies"] = update["dependencies"]
        if update.get("payoff") or update.get("payoff_resolved"):
            data["last_payoff_chapter"] = chapter.order_index
            data["payoff_cooldown"] = int(data.get("reward_window") or 3)
        elif int(data.get("payoff_cooldown") or 0) > 0:
            data["payoff_cooldown"] = max(0, int(data.get("payoff_cooldown") or 0) - 1)
        data["tension"] = max(0, min(100, int(data.get("tension") or 0)))
        data["chapters_to_payoff"] = max(0, int(data.get("chapters_to_payoff") or 0))
        data["last_advanced_chapter"] = chapter.order_index
        state.arc_data = data
        touched.append(state)
    await db.flush()
    return touched
