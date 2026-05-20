"""Foreshadowing normalization and persistence helpers."""

from __future__ import annotations

import uuid

def normalize_foreshadowing_entries(data: dict) -> list[dict]:
    raw = data.get("foreshadowings")
    if not isinstance(raw, list):
        return []
    out: list[dict] = []
    for item in raw:
        if not isinstance(item, dict):
            continue
        desc = (item.get("description") or item.get("desc") or "").strip()
        if not desc:
            continue
        importance = str(item.get("importance") or "medium").lower()
        if importance not in ("high", "medium", "low"):
            importance = "medium"
        plant_idx = item.get("plant_chapter_index") or item.get("chapter_index")
        try:
            plant_idx = int(plant_idx) if plant_idx is not None else None
        except (TypeError, ValueError):
            plant_idx = None
        if plant_idx is not None and plant_idx < 1:
            plant_idx = None
        out.append(
            {
                "description": desc[:2000],
                "importance": importance,
                "plant_chapter_index": plant_idx,
            }
        )
    return out


async def persist_outline_foreshadowings(
    db,
    book_id: uuid.UUID,
    foreshadowing_defs: list[dict],
) -> int:
    from sqlalchemy import select

    from app.models import Chapter, Foreshadowing

    if not foreshadowing_defs:
        return 0
    result = await db.execute(
        select(Chapter.id, Chapter.order_index)
        .where(Chapter.book_id == book_id)
        .order_by(Chapter.order_index)
    )
    by_order = {row.order_index: row.id for row in result.all()}
    max_order = max(by_order.keys()) if by_order else 0
    created = 0
    for fd in foreshadowing_defs:
        plant_id = None
        idx = fd.get("plant_chapter_index")
        if idx is not None and max_order and 1 <= idx <= max_order:
            plant_id = by_order.get(idx)
        db.add(
            Foreshadowing(
                book_id=book_id,
                description=fd["description"],
                importance=fd["importance"],
                status="open",
                planted_chapter_id=plant_id,
            )
        )
        created += 1
    await db.flush()
    return created


async def merge_tail_foreshadowings(
    db,
    book_id: uuid.UUID,
    data: dict,
    from_order_index: int,
) -> int:
    """Keep earlier foreshadowings, replace tail/open foreshadowings."""
    from sqlalchemy import delete, select

    from app.models import Chapter, Foreshadowing

    ch_r = await db.execute(
        select(Chapter.id, Chapter.order_index).where(Chapter.book_id == book_id)
    )
    by_id = {row.id: row.order_index for row in ch_r.all()}
    fs_r = await db.execute(select(Foreshadowing).where(Foreshadowing.book_id == book_id))
    existing = list(fs_r.scalars().all())
    keep_ids: list[uuid.UUID] = []
    for fs in existing:
        if fs.status == "resolved":
            keep_ids.append(fs.id)
            continue
        planted = fs.planted_chapter_id
        if planted and by_id.get(planted, 0) < from_order_index:
            keep_ids.append(fs.id)
    delete_ids = [fs.id for fs in existing if fs.id not in keep_ids]
    if delete_ids:
        await db.execute(delete(Foreshadowing).where(Foreshadowing.id.in_(delete_ids)))
        await db.flush()
    defs = normalize_foreshadowing_entries(data)
    tail_defs = []
    for fd in defs:
        idx = fd.get("plant_chapter_index")
        if idx is not None and idx < from_order_index:
            continue
        tail_defs.append(fd)
    if not tail_defs:
        return 0
    return await persist_outline_foreshadowings(db, book_id, tail_defs)


async def replace_book_foreshadowings(
    db,
    book_id: uuid.UUID,
    data: dict,
) -> int:
    from sqlalchemy import delete

    from app.models import Foreshadowing

    defs = normalize_foreshadowing_entries(data)
    if not defs:
        return 0
    await db.execute(delete(Foreshadowing).where(Foreshadowing.book_id == book_id))
    await db.flush()
    return await persist_outline_foreshadowings(db, book_id, defs)
