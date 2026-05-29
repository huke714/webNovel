from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Chapter, Character, ForeshadowGraphSnapshot, Foreshadowing


async def latest_foreshadow_graph(
    db: AsyncSession,
    book_id: uuid.UUID,
    chapter_id: uuid.UUID | None = None,
) -> ForeshadowGraphSnapshot | None:
    query = select(ForeshadowGraphSnapshot).where(ForeshadowGraphSnapshot.book_id == book_id)
    if chapter_id:
        query = query.where(ForeshadowGraphSnapshot.chapter_id == chapter_id)
    result = await db.execute(query.order_by(ForeshadowGraphSnapshot.created_at.desc()).limit(1))
    return result.scalar_one_or_none()


async def build_foreshadow_graph_data(
    db: AsyncSession,
    book_id: uuid.UUID,
    current_order: int,
) -> dict[str, Any]:
    result = await db.execute(select(Foreshadowing).where(Foreshadowing.book_id == book_id))
    items = list(result.scalars().all())
    char_result = await db.execute(select(Character).where(Character.book_id == book_id))
    characters = list(char_result.scalars().all())
    planted_ids = [f.planted_chapter_id for f in items if f.planted_chapter_id]
    chapter_orders: dict[uuid.UUID, int] = {}
    if planted_ids:
        ch_result = await db.execute(select(Chapter.id, Chapter.order_index).where(Chapter.id.in_(planted_ids)))
        chapter_orders = {row[0]: row[1] for row in ch_result.all()}

    nodes = []
    edges = []
    overdue = []
    recommendations = []
    for item in items:
        planted_order = chapter_orders.get(item.planted_chapter_id, 0) if item.planted_chapter_id else 0
        age = current_order - planted_order if planted_order else 0
        urgency = min(1.0, 0.25 + age / 30) if item.status == "open" else 0
        related = [c.name for c in characters if c.name and c.name in item.description]
        node = {
            "id": str(item.id),
            "type": "伏笔",
            "description": item.description,
            "importance": item.importance,
            "urgency": urgency,
            "plant_chapter": planted_order,
            "expected_payoff": planted_order + 20 if planted_order else 0,
            "related_characters": related,
            "linked_events": [f"埋设于第{planted_order}章"] if planted_order else [],
            "payoff_mode": "反转",
            "status": item.status,
        }
        nodes.append(node)
        for name in related:
            edges.append(
                {
                    "source": str(item.id),
                    "target": f"character:{name}",
                    "type": "related_character",
                    "label": "关联人物",
                }
            )
        if item.resolved_chapter_id:
            edges.append(
                {
                    "source": str(item.id),
                    "target": f"chapter:{item.resolved_chapter_id}",
                    "type": "payoff_chapter",
                    "label": "回收章节",
                }
            )
        if item.status == "open" and age > 20:
            overdue.append(node)
        if item.status == "open" and (age >= 8 or item.importance == "high"):
            recommendations.append(
                {
                    "foreshadowing_id": str(item.id),
                    "action": "advance" if age < 20 else "payoff",
                    "reason": "伏笔已积累足够章节，适合推进或回收",
                    "urgency": urgency,
                }
            )
    open_nodes = [n for n in nodes if n.get("status") == "open"]
    return {
        "chapter_order": current_order,
        "nodes": nodes,
        "open": open_nodes,
        "open_foreshadowings": open_nodes,
        "edges": edges,
        "overdue": overdue,
        "recommendations": recommendations[:8],
    }


async def save_foreshadow_graph_snapshot(
    db: AsyncSession,
    book_id: uuid.UUID,
    chapter: Chapter | None,
    *,
    source: str = "runtime",
) -> ForeshadowGraphSnapshot:
    data = await build_foreshadow_graph_data(db, book_id, chapter.order_index if chapter else 0)
    snap = ForeshadowGraphSnapshot(
        book_id=book_id,
        chapter_id=chapter.id if chapter else None,
        chapter_order=chapter.order_index if chapter else 0,
        graph_data=data,
        source=source,
    )
    db.add(snap)
    await db.flush()
    return snap
