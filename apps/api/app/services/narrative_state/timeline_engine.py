from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Book, Character, Chapter, StoryTimelineSnapshot

UNKNOWN_LOCATIONS = {"未定地点", "未知地点", "未知", "不明", "待定"}


async def latest_timeline(
    db: AsyncSession,
    book_id: uuid.UUID,
    *,
    through_order: int | None = None,
) -> StoryTimelineSnapshot | None:
    query = select(StoryTimelineSnapshot).where(StoryTimelineSnapshot.book_id == book_id)
    if through_order is not None:
        query = query.where(StoryTimelineSnapshot.chapter_order <= through_order)
    result = await db.execute(
        query.order_by(StoryTimelineSnapshot.chapter_order.desc(), StoryTimelineSnapshot.created_at.desc())
        .limit(1)
    )
    return result.scalar_one_or_none()


def default_timeline(book: Book, characters: list[Character]) -> dict[str, Any]:
    base_location = (book.metadata_ or {}).get("initial_location") or "未定地点"
    return {
        "current_day": 1,
        "current_time": "morning",
        "weather": "clear",
        "active_events": [],
        "character_locations": {c.name: base_location for c in characters[:30]},
        "location_time_costs": {},
    }


async def get_or_seed_timeline(
    db: AsyncSession,
    book: Book,
    characters: list[Character],
    *,
    chapter: Chapter | None = None,
) -> StoryTimelineSnapshot:
    snap = await latest_timeline(db, book.id, through_order=chapter.order_index if chapter else None)
    if snap:
        return snap
    snap = StoryTimelineSnapshot(
        book_id=book.id,
        chapter_id=chapter.id if chapter else None,
        chapter_order=chapter.order_index if chapter else 0,
        timeline_data=default_timeline(book, characters),
        source="seed",
    )
    db.add(snap)
    await db.flush()
    return snap


def is_unknown_location(value: Any) -> bool:
    return str(value or "").strip() in UNKNOWN_LOCATIONS


def validate_timeline(scene_plan: dict[str, Any], timeline_data: dict[str, Any]) -> list[dict[str, Any]]:
    issues: list[dict[str, Any]] = []
    locations = timeline_data.get("character_locations") or {}
    travel_costs = timeline_data.get("location_time_costs") or {}
    for scene in scene_plan.get("scenes") or []:
        scene_location = scene.get("location")
        scene_text = " ".join(str(scene.get(k) or "") for k in ("goal", "conflict"))
        for participant in scene.get("participants") or []:
            known = locations.get(participant)
            if (
                known
                and scene_location
                and known != scene_location
                and not is_unknown_location(known)
                and not is_unknown_location(scene_location)
            ):
                cost_key = f"{known}->{scene_location}"
                has_travel_beat = any(k in scene_text for k in ("前往", "赶到", "来到", "返回", "移动", "入城", "出城"))
                issues.append(
                    {
                        "severity": "warn" if has_travel_beat or travel_costs.get(cost_key) else "block",
                        "category": "timeline.location",
                        "message": f"{participant} 当前记录在「{known}」，Scene 计划出现在「{scene_location}」",
                        "suggestion": "补充移动节拍、设置行程耗时，或调整场景参与者",
                        "source": "deterministic",
                    }
                )
    current_time = str(timeline_data.get("current_time") or "")
    plan_text = " ".join(
        str(scene.get("goal") or "") + " " + str(scene.get("conflict") or "")
        for scene in scene_plan.get("scenes") or []
    )
    if current_time == "night" and any(k in plan_text for k in ("上午", "清晨", "天刚亮")):
        issues.append(
            {
                "severity": "block",
                "category": "timeline.time_order",
                "message": "当前时间为夜晚，但 Scene 计划跳回上午/清晨",
                "suggestion": "推进到下一日，或改写场景时间",
                "source": "deterministic",
            }
        )
    return issues


async def append_timeline_snapshot(
    db: AsyncSession,
    book_id: uuid.UUID,
    chapter: Chapter,
    previous: dict[str, Any],
    update: dict[str, Any],
    *,
    source: str = "mutation",
) -> StoryTimelineSnapshot:
    data = dict(previous or {})
    day_delta = update.get("current_day_delta")
    if isinstance(day_delta, int):
        data["current_day"] = max(1, int(data.get("current_day") or 1) + day_delta)
    for key in ("current_time", "weather", "active_events"):
        if update.get(key) not in (None, "", []):
            data[key] = update[key]
    if isinstance(update.get("character_locations"), dict):
        merged = dict(data.get("character_locations") or {})
        merged.update(update["character_locations"])
        data["character_locations"] = merged
    snap = StoryTimelineSnapshot(
        book_id=book_id,
        chapter_id=chapter.id,
        chapter_order=chapter.order_index,
        timeline_data=data,
        source=source,
    )
    db.add(snap)
    await db.flush()
    return snap
