from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import (
    BeatPlan,
    Book,
    Chapter,
    Character,
    CharacterGraphSnapshot,
    CharacterRelationshipState,
    CharacterStateMachine,
    ConsistencyReport,
    NarrativeStateEvent,
    ScenePlan,
    StoryArcState,
    StoryRuntimeState,
    StoryTimelineSnapshot,
    WorldSetting,
)
from app.services.character_graph import coerce_character_graph_data, get_latest_snapshot
from app.services.narrative_state.arc_engine import arc_recommendations, ensure_arc_states
from app.services.narrative_state.character_machine import (
    ensure_character_machines,
    latest_character_states,
)
from app.services.narrative_state.foreshadow_graph import (
    latest_foreshadow_graph,
    save_foreshadow_graph_snapshot,
)
from app.services.narrative_state.relationship_engine import sync_relationship_states
from app.services.narrative_state.timeline_engine import get_or_seed_timeline, latest_timeline
from app.services.narrative_state.event_log import NarrativeStateEventLog
from app.services.narrative_state.narrative_engine_config import (
    DEFAULT_NSE_VERSION,
    get_narrative_engine_version,
    use_event_replay,
)

RUNTIME_VERSION = DEFAULT_NSE_VERSION

# Re-export for callers that import from runtime module
from app.workflows.narrative_prompt_format import format_for_prompt  # noqa: E402,F401


class StoryRuntimeEngine:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def load(
        self,
        book_id: uuid.UUID,
        chapter_id: uuid.UUID | None = None,
        *,
        rebuild: bool = False,
    ) -> StoryRuntimeState:
        book = await self._book(book_id)
        chapter = await self._chapter(chapter_id) if chapter_id else None
        nse_version = get_narrative_engine_version(book.metadata_)
        if rebuild:
            await self._rebuild_from_events(book_id, chapter.order_index if chapter else None)
        characters = await self._characters(book_id)
        machines = await ensure_character_machines(self.db, book, characters)
        graph_snap = await get_latest_snapshot(self.db, book_id)
        graph = None
        if graph_snap and graph_snap.graph_data:
            try:
                graph = coerce_character_graph_data(graph_snap.graph_data)
            except Exception:
                graph = None
        relationships = await sync_relationship_states(self.db, book_id, characters, graph)
        timeline = await get_or_seed_timeline(self.db, book, characters, chapter=chapter)
        arcs = await ensure_arc_states(self.db, book)
        fs_graph = await latest_foreshadow_graph(self.db, book_id, chapter.id if chapter else None)
        if not fs_graph or rebuild:
            fs_graph = await save_foreshadow_graph_snapshot(self.db, book_id, chapter, source="runtime")

        state = await self._runtime(book_id)
        if use_event_replay(book.metadata_) and state and not rebuild:
            data = dict(state.state_data or {})
            data["version"] = nse_version
            await self._apply_active_event_overlay(data, chapter.order_index if chapter else None)
        else:
            data = await self._build_state_data(
                book,
                chapter,
                characters,
                machines,
                relationships,
                timeline,
                arcs,
                fs_graph,
                graph_snap,
            )
            data["version"] = nse_version
        if rebuild or not state:
            if not state:
                state = StoryRuntimeState(book_id=book_id, version=nse_version, state_data=data)
                self.db.add(state)
            else:
                state.state_data = data
                state.version = nse_version
        else:
            state.state_data = data
            state.version = nse_version
        meta = dict(book.metadata_ or {})
        if meta.get("narrative_engine_version") != nse_version:
            meta["narrative_engine_version"] = nse_version
            book.metadata_ = meta
        await self.db.flush()
        return state

    async def overview(
        self,
        book_id: uuid.UUID,
        chapter_id: uuid.UUID | None = None,
    ) -> dict[str, Any]:
        runtime = await self._runtime(book_id)
        if not runtime or chapter_id:
            runtime = await self.load(book_id, chapter_id)
        event_log = NarrativeStateEventLog(self.db)
        return {
            "runtime": runtime,
            "character_machines": await self._all(CharacterStateMachine, book_id),
            "relationship_states": await self._all(CharacterRelationshipState, book_id),
            "latest_timeline": await latest_timeline(
                self.db,
                book_id,
                through_order=(await self._chapter(chapter_id)).order_index if chapter_id else None,
            ),
            "arc_states": await self._all(StoryArcState, book_id),
            "latest_scene_plan": await self._latest(ScenePlan, book_id, chapter_id),
            "latest_beat_plan": await self._latest(BeatPlan, book_id, chapter_id),
            "latest_foreshadow_graph": await latest_foreshadow_graph(self.db, book_id, chapter_id),
            "latest_consistency_report": await self._latest(ConsistencyReport, book_id, chapter_id),
            "recent_events": await event_log.recent_events(book_id),
            "latest_mutation_log": await event_log.latest_mutation_log(book_id, chapter_id),
        }

    async def _build_state_data(
        self,
        book: Book,
        chapter: Chapter | None,
        characters: list[Character],
        machines: list[CharacterStateMachine],
        relationships: list[CharacterRelationshipState],
        timeline: StoryTimelineSnapshot,
        arcs: list[StoryArcState],
        fs_graph: Any,
        graph_snap: CharacterGraphSnapshot | None,
    ) -> dict[str, Any]:
        latest_states = await latest_character_states(
            self.db,
            characters,
            through_order=chapter.order_index if chapter else None,
        )
        world_setting = await self._world_setting(book.id)
        data = {
            "version": RUNTIME_VERSION,
            "book": {
                "id": str(book.id),
                "title": book.title,
                "genre": book.genre,
                "target_words": book.target_words,
                "protagonist_name": (book.metadata_ or {}).get("protagonist_name", ""),
            },
            "world": self._world_state(world_setting),
            "chapter": {
                "id": str(chapter.id) if chapter else "",
                "order_index": chapter.order_index if chapter else 0,
                "title": chapter.title if chapter else "",
                "outline": chapter.outline_snapshot if chapter else {},
            },
            "characters": [
                {
                    "id": str(c.id),
                    "name": c.name,
                    "base": {
                        "personality_tags": c.personality_tags or [],
                        "goals": c.goals,
                        "weaknesses": c.weaknesses,
                    },
                    "latest_state": latest_states.get(str(c.id), {}),
                    "machine": next((m.state_data for m in machines if m.character_id == c.id), {}),
                }
                for c in characters
            ],
            "relationships": [r.relation_data for r in relationships],
            "timeline": timeline.timeline_data,
            "arcs": [a.arc_data for a in arcs],
            "arc_recommendations": arc_recommendations(arcs),
            "foreshadow_graph": fs_graph.graph_data if fs_graph else {},
            "character_graph_snapshot_id": str(graph_snap.id) if graph_snap else "",
        }
        await self._apply_active_event_overlay(data, chapter.order_index if chapter else None)
        return data

    async def _runtime(self, book_id: uuid.UUID) -> StoryRuntimeState | None:
        result = await self.db.execute(select(StoryRuntimeState).where(StoryRuntimeState.book_id == book_id))
        return result.scalar_one_or_none()

    async def _book(self, book_id: uuid.UUID) -> Book:
        result = await self.db.execute(select(Book).where(Book.id == book_id))
        return result.scalar_one()

    async def _chapter(self, chapter_id: uuid.UUID | None) -> Chapter | None:
        if not chapter_id:
            return None
        result = await self.db.execute(select(Chapter).where(Chapter.id == chapter_id))
        return result.scalar_one_or_none()

    async def _characters(self, book_id: uuid.UUID) -> list[Character]:
        result = await self.db.execute(select(Character).where(Character.book_id == book_id))
        return list(result.scalars().all())

    async def _world_setting(self, book_id: uuid.UUID) -> WorldSetting | None:
        result = await self.db.execute(select(WorldSetting).where(WorldSetting.book_id == book_id))
        return result.scalar_one_or_none()

    def _world_state(self, world_setting: WorldSetting | None) -> dict[str, Any]:
        if not world_setting:
            return {
                "era_background": "",
                "power_system": {},
                "factions": [],
                "key_rules": [],
                "forbidden_breaks": [],
            }
        power = dict(world_setting.power_system or {})
        forbidden = []
        for rule in world_setting.key_rules or []:
            text = str(rule)
            if any(k in text for k in ("禁止", "不能", "不可", "不允许")):
                forbidden.append(text)
        return {
            "era_background": world_setting.era_background or "",
            "power_system": power,
            "power_levels": power.get("levels") or power.get("境界") or [],
            "factions": world_setting.factions or [],
            "key_rules": world_setting.key_rules or [],
            "forbidden_breaks": forbidden,
        }

    async def _all(self, model: Any, book_id: uuid.UUID) -> list[Any]:
        result = await self.db.execute(select(model).where(model.book_id == book_id))
        return list(result.scalars().all())

    async def _latest(
        self,
        model: Any,
        book_id: uuid.UUID,
        chapter_id: uuid.UUID | None = None,
    ) -> Any | None:
        query = select(model).where(model.book_id == book_id)
        if chapter_id is not None and hasattr(model, "chapter_id"):
            query = query.where(model.chapter_id == chapter_id)
        result = await self.db.execute(query.order_by(model.created_at.desc()).limit(1))
        return result.scalar_one_or_none()

    async def _rebuild_from_events(self, book_id: uuid.UUID, through_order: int | None = None) -> None:
        """Rebuild runtime overlay from active mutation events up to through_order."""
        state = await self._runtime(book_id)
        if not state or not state.state_data:
            return
        data = dict(state.state_data)
        data.pop("replay", None)
        await self._apply_active_event_overlay(data, through_order)
        state.state_data = data
        state.version = get_narrative_engine_version(
            (await self._book(book_id)).metadata_
        )

    async def _apply_active_event_overlay(self, data: dict[str, Any], through_order: int | None) -> None:
        book_id = uuid.UUID(str((data.get("book") or {}).get("id")))
        query = select(NarrativeStateEvent).where(
            NarrativeStateEvent.book_id == book_id,
            NarrativeStateEvent.event_type == "mutation",
            NarrativeStateEvent.active.is_(True),
        )
        if through_order is not None:
            query = query.where(NarrativeStateEvent.chapter_order <= through_order)
        result = await self.db.execute(query.order_by(NarrativeStateEvent.chapter_order.asc(), NarrativeStateEvent.created_at.asc()))
        events = list(result.scalars().all())
        for event in events:
            after = event.after_state or {}
            if after.get("relationships"):
                self._merge_relationship_overlay(data, after["relationships"])
            if after.get("timeline"):
                data["timeline"] = after["timeline"]
            if after.get("arcs"):
                data["arcs"] = after["arcs"]
            if after.get("foreshadow_graph"):
                data["foreshadow_graph"] = after["foreshadow_graph"]
        data["replay"] = {
            "source": "narrative_state_events",
            "active_event_count": len(events),
            "through_order": through_order or 0,
        }

    def _merge_relationship_overlay(self, data: dict[str, Any], overlay: list[dict[str, Any]]) -> None:
        relationships = list(data.get("relationships") or [])
        for patched in overlay:
            names = {str(patched.get("source") or ""), str(patched.get("target") or "")}
            for index, current in enumerate(relationships):
                if {str(current.get("source") or ""), str(current.get("target") or "")} == names:
                    relationships[index] = {**current, **patched}
                    break
            else:
                relationships.append(patched)
        data["relationships"] = relationships
