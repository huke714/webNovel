import uuid

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import get_current_user
from app.database import get_db
from app.models import Book, Chapter, CharacterGraphCorrection, CharacterGraphSnapshot, User
from app.services.character_graph import (
    CharacterGraphService,
    build_seed_graph,
    coerce_character_graph_data,
    get_latest_snapshot,
    graph_to_storable_dict,
)
from webnovel_shared.schemas import (
    CharacterGraphCorrectionCreate,
    CharacterGraphCorrectionOut,
    CharacterGraphData,
    CharacterGraphSnapshotOut,
    CharacterGraphSnapshotSummary,
)

router = APIRouter(tags=["character-graph"])


async def _get_owned_book(db: AsyncSession, book_id: uuid.UUID, user_id: uuid.UUID) -> Book:
    role_result = await db.execute(select(User.role).where(User.id == user_id))
    query = select(Book).where(Book.id == book_id)
    if role_result.scalar_one_or_none() != "admin":
        query = query.where(Book.user_id == user_id)
    result = await db.execute(query)
    book = result.scalar_one_or_none()
    if not book:
        raise HTTPException(404, "Book not found")
    return book


async def _get_owned_chapter(
    db: AsyncSession, chapter_id: uuid.UUID, user_id: uuid.UUID
) -> tuple[Chapter, Book]:
    result = await db.execute(
        select(Chapter, Book)
        .join(Book, Book.id == Chapter.book_id)
        .where(Chapter.id == chapter_id)
    )
    row = result.one_or_none()
    if row and row[1].user_id != user_id:
        role_result = await db.execute(select(User.role).where(User.id == user_id))
        if role_result.scalar_one_or_none() != "admin":
            row = None
    if not row:
        raise HTTPException(404, "Chapter not found")
    return row[0], row[1]


def _snapshot_out(snap: CharacterGraphSnapshot) -> CharacterGraphSnapshotOut:
    graph_data = snap.graph_data or {}
    try:
        graph = coerce_character_graph_data(graph_data)
    except Exception:
        graph = CharacterGraphData()
    return CharacterGraphSnapshotOut(
        id=snap.id,
        book_id=snap.book_id,
        chapter_id=snap.chapter_id,
        chapter_order=snap.chapter_order,
        source=snap.source,
        created_at=snap.created_at,
        graph=graph,
    )


@router.get("/books/{book_id}/character-graph", response_model=CharacterGraphSnapshotOut)
async def get_character_graph(
    book_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    book = await _get_owned_book(db, book_id, user.id)
    latest = await get_latest_snapshot(db, book_id)
    if latest:
        return _snapshot_out(latest)

    service = CharacterGraphService(db)
    characters = await service.load_characters(book_id)
    graph = build_seed_graph(book, characters)
    snap = CharacterGraphSnapshot(
        book_id=book_id,
        chapter_order=0,
        graph_data=graph_to_storable_dict(graph),
        source="seed",
    )
    db.add(snap)
    await db.flush()
    await db.refresh(snap)
    return _snapshot_out(snap)


@router.get("/books/{book_id}/character-graph/history", response_model=list[CharacterGraphSnapshotSummary])
async def list_character_graph_history(
    book_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await _get_owned_book(db, book_id, user.id)
    result = await db.execute(
        select(CharacterGraphSnapshot)
        .where(CharacterGraphSnapshot.book_id == book_id)
        .order_by(CharacterGraphSnapshot.created_at.desc())
        .limit(50)
    )
    summaries: list[CharacterGraphSnapshotSummary] = []
    for snap in result.scalars().all():
        gd = snap.graph_data or {}
        summaries.append(
            CharacterGraphSnapshotSummary(
                id=snap.id,
                book_id=snap.book_id,
                chapter_id=snap.chapter_id,
                chapter_order=snap.chapter_order,
                source=snap.source,
                created_at=snap.created_at,
                node_count=len(gd.get("nodes") or []),
                edge_count=len(gd.get("edges") or []),
            )
        )
    return summaries


@router.get("/books/{book_id}/character-graph/corrections", response_model=list[CharacterGraphCorrectionOut])
async def list_character_graph_corrections(
    book_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await _get_owned_book(db, book_id, user.id)
    result = await db.execute(
        select(CharacterGraphCorrection)
        .where(CharacterGraphCorrection.book_id == book_id)
        .order_by(CharacterGraphCorrection.created_at.asc())
    )
    return [
        CharacterGraphCorrectionOut(
            id=c.id,
            book_id=c.book_id,
            source_name=c.source_name,
            target_name=c.target_name,
            relation=c.relation,
            strength=c.strength,
            bidirectional=c.bidirectional,
            relation_type=c.relation_type,
            reason=c.reason,
            chapter_order=c.chapter_order,
            created_at=c.created_at,
        )
        for c in result.scalars().all()
    ]


@router.post("/books/{book_id}/character-graph/corrections", response_model=CharacterGraphSnapshotOut)
async def create_character_graph_correction(
    book_id: uuid.UUID,
    body: CharacterGraphCorrectionCreate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    book = await _get_owned_book(db, book_id, user.id)
    service = CharacterGraphService(db)
    snap = await service.apply_user_correction(book, body, user)
    await db.refresh(snap)
    return _snapshot_out(snap)


@router.post("/chapters/{chapter_id}/character-graph/update", response_model=CharacterGraphSnapshotOut)
async def update_character_graph_from_chapter(
    chapter_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    chapter, book = await _get_owned_chapter(db, chapter_id, user.id)
    service = CharacterGraphService(db)
    try:
        snap = await service.update_from_chapter(book, chapter, user=user)
    except ValueError as e:
        raise HTTPException(400, str(e)) from e
    except Exception as e:
        raise HTTPException(502, f"关系图更新失败：{e}") from e
    await db.refresh(snap)
    return _snapshot_out(snap)
