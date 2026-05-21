from __future__ import annotations

import hashlib
import json
import uuid
from typing import Any

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import NarrativeStateEvent, StateMutationLog


def stable_state_hash(value: Any) -> str:
    raw = json.dumps(value or {}, ensure_ascii=False, sort_keys=True, default=str)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def diff_states(before: Any, after: Any) -> dict[str, Any]:
    changes: list[dict[str, Any]] = []

    def walk(path: str, left: Any, right: Any) -> None:
        if left == right:
            return
        if isinstance(left, dict) and isinstance(right, dict):
            for key in sorted(set(left) | set(right)):
                next_path = f"{path}.{key}" if path else str(key)
                walk(next_path, left.get(key), right.get(key))
            return
        changes.append({"path": path or "$", "before": left, "after": right})

    walk("", before or {}, after or {})
    return {"changed": len(changes), "changes": changes[:200]}


def mutation_scope(runtime_state: dict[str, Any], mutation: dict[str, Any]) -> dict[str, Any]:
    relationships = runtime_state.get("relationships") or []
    rel_updates = mutation.get("relationship_updates") or []
    touched_relationships = []
    for update in rel_updates:
        names = {str(update.get("source") or ""), str(update.get("target") or "")}
        match = next(
            (
                rel
                for rel in relationships
                if {
                    str(rel.get("source") or ""),
                    str(rel.get("target") or ""),
                }
                == names
            ),
            None,
        )
        if match:
            touched_relationships.append(match)
    return {
        "characters": runtime_state.get("characters") or [],
        "relationships": touched_relationships,
        "timeline": runtime_state.get("timeline") or {},
        "arcs": runtime_state.get("arcs") or [],
        "foreshadow_graph": runtime_state.get("foreshadow_graph") or {},
    }


class NarrativeStateEventLog:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def supersede_chapter_mutations(
        self,
        book_id: uuid.UUID,
        chapter_id: uuid.UUID,
        *,
        excluding_hash: str = "",
    ) -> int:
        query = (
            update(NarrativeStateEvent)
            .where(
                NarrativeStateEvent.book_id == book_id,
                NarrativeStateEvent.chapter_id == chapter_id,
                NarrativeStateEvent.event_type == "mutation",
                NarrativeStateEvent.active.is_(True),
            )
            .values(active=False, status="superseded")
        )
        if excluding_hash:
            query = query.where(NarrativeStateEvent.mutation_hash != excluding_hash)
        result = await self.db.execute(query)
        await self.db.execute(
            update(StateMutationLog)
            .where(
                StateMutationLog.book_id == book_id,
                StateMutationLog.chapter_id == chapter_id,
                StateMutationLog.active.is_(True),
            )
            .values(active=False, status="superseded")
        )
        return result.rowcount or 0

    async def existing_active_mutation(
        self,
        book_id: uuid.UUID,
        chapter_id: uuid.UUID,
        mutation_hash: str,
    ) -> NarrativeStateEvent | None:
        result = await self.db.execute(
            select(NarrativeStateEvent)
            .where(
                NarrativeStateEvent.book_id == book_id,
                NarrativeStateEvent.chapter_id == chapter_id,
                NarrativeStateEvent.event_type == "mutation",
                NarrativeStateEvent.mutation_hash == mutation_hash,
                NarrativeStateEvent.active.is_(True),
            )
            .order_by(NarrativeStateEvent.created_at.desc())
            .limit(1)
        )
        return result.scalar_one_or_none()

    async def record_event(
        self,
        *,
        book_id: uuid.UUID,
        chapter_id: uuid.UUID | None,
        chapter_order: int = 0,
        event_type: str,
        source: str,
        payload: dict[str, Any],
        before_state: dict[str, Any] | None = None,
        after_state: dict[str, Any] | None = None,
        mutation_hash: str = "",
        source_run_id: uuid.UUID | None = None,
        status: str = "applied",
        error: str = "",
        active: bool = True,
        idempotency_key: str | None = None,
    ) -> NarrativeStateEvent:
        key = idempotency_key or f"{book_id}:{chapter_id or 'book'}:{event_type}:{mutation_hash or uuid.uuid4()}"
        event = NarrativeStateEvent(
            book_id=book_id,
            chapter_id=chapter_id,
            chapter_order=chapter_order,
            event_type=event_type,
            source=source,
            source_run_id=source_run_id,
            mutation_hash=mutation_hash,
            idempotency_key=key,
            active=active,
            before_state=before_state or {},
            after_state=after_state or {},
            diff=diff_states(before_state or {}, after_state or {}),
            payload=payload,
            status=status,
            error=error,
        )
        self.db.add(event)
        await self.db.flush()
        return event

    async def record_mutation_log(
        self,
        *,
        event: NarrativeStateEvent | None,
        book_id: uuid.UUID,
        chapter_id: uuid.UUID,
        chapter_order: int,
        mutation_hash: str,
        mutation_data: dict[str, Any],
        before_state: dict[str, Any],
        after_state: dict[str, Any],
        applied: bool,
        status: str,
        active: bool = True,
        error: str = "",
    ) -> StateMutationLog:
        log = StateMutationLog(
            event_id=event.id if event else None,
            book_id=book_id,
            chapter_id=chapter_id,
            chapter_order=chapter_order,
            mutation_hash=mutation_hash,
            active=active,
            applied=applied,
            before_state=before_state,
            after_state=after_state,
            diff=diff_states(before_state, after_state),
            mutation_data=mutation_data,
            status=status,
            error=error,
        )
        self.db.add(log)
        await self.db.flush()
        return log

    async def recent_events(self, book_id: uuid.UUID, limit: int = 30) -> list[NarrativeStateEvent]:
        result = await self.db.execute(
            select(NarrativeStateEvent)
            .where(NarrativeStateEvent.book_id == book_id)
            .order_by(NarrativeStateEvent.created_at.desc())
            .limit(limit)
        )
        return list(result.scalars().all())

    async def latest_mutation_log(
        self,
        book_id: uuid.UUID,
        chapter_id: uuid.UUID | None = None,
    ) -> StateMutationLog | None:
        query = select(StateMutationLog).where(StateMutationLog.book_id == book_id)
        if chapter_id:
            query = query.where(StateMutationLog.chapter_id == chapter_id)
        result = await self.db.execute(query.order_by(StateMutationLog.created_at.desc()).limit(1))
        return result.scalar_one_or_none()
