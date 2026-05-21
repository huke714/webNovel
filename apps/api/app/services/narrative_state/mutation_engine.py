from __future__ import annotations

import json
import hashlib
import uuid
from copy import deepcopy
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import (
    BeatPlan,
    Chapter,
    Character,
    CharacterRelationshipState,
    CharacterState,
    Foreshadowing,
    ScenePlan,
)
from app.services.narrative_state.arc_engine import apply_arc_updates
from app.services.narrative_state.character_machine import apply_character_update
from app.services.narrative_state.event_log import NarrativeStateEventLog, diff_states, mutation_scope
from app.services.narrative_state.foreshadow_graph import save_foreshadow_graph_snapshot
from app.services.narrative_state.relationship_engine import apply_relationship_mutation
from app.services.narrative_state.runtime import StoryRuntimeEngine
from app.services.narrative_state.timeline_engine import append_timeline_snapshot, latest_timeline
from app.services.router_factory import get_model_router
from app.workflows.output_normalizer import parse_json
from webnovel_model_router import ModelRouter
from webnovel_prompts import PromptTemplate, render_template
from webnovel_shared.constants import TaskType
from webnovel_shared.schemas import ChapterGenerateResult


class StateMutationEngine:
    def __init__(self, db: AsyncSession, router: ModelRouter | None = None):
        self.db = db
        self.router = router or get_model_router()

    async def mutate_after_generation(
        self,
        chapter: Chapter,
        result: ChapterGenerateResult,
        *,
        runtime_state: dict[str, Any] | None = None,
        preview_only: bool = False,
    ) -> dict[str, Any]:
        mutation_hash = self._mutation_hash(chapter, result)
        meta = dict(chapter.generation_meta or {})
        event_log = NarrativeStateEventLog(self.db)
        existing_event = await event_log.existing_active_mutation(chapter.book_id, chapter.id, mutation_hash)
        if not preview_only and existing_event:
            existing = dict(existing_event.payload or meta.get("narrative_state_mutation") or {})
            existing["skipped"] = True
            existing["skip_reason"] = "同一章节正文的状态变更已应用，避免重复推进状态"
            existing["diff"] = existing_event.diff
            return existing
        runtime = runtime_state or (await StoryRuntimeEngine(self.db).load(chapter.book_id, chapter.id)).state_data
        scene_plan = await self._latest(ScenePlan, chapter.id)
        beat_plan = await self._latest(BeatPlan, chapter.id)
        mutation = await self._llm_mutation(chapter, result, runtime, scene_plan, beat_plan)
        if not mutation:
            mutation = self._fallback_mutation(result)
        mutation["mutation_hash"] = mutation_hash
        before_state = mutation_scope(runtime, mutation)
        preview_after = self._preview_state(before_state, mutation)
        mutation["before_state"] = before_state
        mutation["after_state"] = preview_after
        mutation["diff"] = diff_states(before_state, preview_after)
        if preview_only:
            mutation["preview_only"] = True
            await event_log.record_mutation_log(
                event=None,
                book_id=chapter.book_id,
                chapter_id=chapter.id,
                chapter_order=chapter.order_index,
                mutation_hash=mutation_hash,
                mutation_data=mutation,
                before_state=before_state,
                after_state=preview_after,
                applied=False,
                status="preview",
                active=False,
            )
            return mutation
        superseded_count = await event_log.supersede_chapter_mutations(
            chapter.book_id,
            chapter.id,
            excluding_hash=mutation_hash,
        )
        await self._apply(chapter, result, mutation, runtime)
        runtime_after = (await StoryRuntimeEngine(self.db).load(chapter.book_id, chapter.id, rebuild=True)).state_data
        after_state = mutation_scope(runtime_after, mutation)
        mutation["after_state"] = after_state
        mutation["diff"] = diff_states(before_state, after_state)
        mutation["superseded_previous_mutations"] = superseded_count
        event = await event_log.record_event(
            book_id=chapter.book_id,
            chapter_id=chapter.id,
            chapter_order=chapter.order_index,
            event_type="mutation",
            source="state_mutation_engine",
            payload=mutation,
            before_state=before_state,
            after_state=after_state,
            mutation_hash=mutation_hash,
            status="applied",
            idempotency_key=f"{chapter.book_id}:{chapter.id}:mutation:{mutation_hash}",
        )
        await event_log.record_mutation_log(
            event=event,
            book_id=chapter.book_id,
            chapter_id=chapter.id,
            chapter_order=chapter.order_index,
            mutation_hash=mutation_hash,
            mutation_data=mutation,
            before_state=before_state,
            after_state=after_state,
            applied=True,
            status="applied",
        )
        meta["narrative_state_mutation"] = mutation
        meta["narrative_state_version"] = "nse-v1"
        meta["narrative_state_mutation_hash"] = mutation_hash
        meta["narrative_state_mutation_applied"] = True
        meta["narrative_state_mutation_applied_at"] = datetime.now(timezone.utc).isoformat()
        chapter.generation_meta = meta
        await self.db.flush()
        return mutation

    async def preview_after_generation(
        self,
        chapter: Chapter,
        result: ChapterGenerateResult,
        *,
        runtime_state: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        return await self.mutate_after_generation(
            chapter,
            result,
            runtime_state=runtime_state,
            preview_only=True,
        )

    async def _apply(
        self,
        chapter: Chapter,
        result: ChapterGenerateResult,
        mutation: dict[str, Any],
        runtime_state: dict[str, Any],
    ) -> None:
        characters = await self._characters(chapter.book_id)
        by_id = {str(c.id): c for c in characters}
        by_name = {c.name: c for c in characters}
        for update in result.character_state_updates:
            character = by_id.get(str(update.character_id))
            if character:
                await apply_character_update(self.db, chapter.book_id, character.id, update.changes)
        for update in mutation.get("character_updates") or []:
            character = by_name.get(str(update.get("character_name") or update.get("name") or ""))
            if not character:
                continue
            changes = {
                "emotion_state": update.get("emotion_state") or {},
                "current_goal": update.get("current_goal") or "",
                "forbidden_behaviors": update.get("forbidden_behaviors") or [],
            }
            await apply_character_update(self.db, chapter.book_id, character.id, changes)
            self.db.add(CharacterState(character_id=character.id, chapter_id=chapter.id, state_data=changes))

        await self._apply_relationships(chapter.book_id, mutation.get("relationship_updates") or [])
        previous_timeline = await latest_timeline(self.db, chapter.book_id)
        await append_timeline_snapshot(
            self.db,
            chapter.book_id,
            chapter,
            previous_timeline.timeline_data if previous_timeline else runtime_state.get("timeline") or {},
            mutation.get("timeline_update") or {},
            source="mutation",
        )
        await apply_arc_updates(self.db, chapter.book_id, chapter, mutation.get("arc_updates") or [])
        await self._apply_foreshadow_updates(chapter, mutation.get("foreshadow_updates") or {})
        await save_foreshadow_graph_snapshot(self.db, chapter.book_id, chapter, source="mutation")

    async def _apply_relationships(
        self,
        book_id: uuid.UUID,
        updates: list[dict[str, Any]],
    ) -> None:
        if not updates:
            return
        result = await self.db.execute(select(CharacterRelationshipState).where(CharacterRelationshipState.book_id == book_id))
        states = list(result.scalars().all())
        for update in updates:
            names = {str(update.get("source") or ""), str(update.get("target") or "")}
            match = next(
                (
                    state
                    for state in states
                    if {
                        str((state.relation_data or {}).get("source") or ""),
                        str((state.relation_data or {}).get("target") or ""),
                    }
                    == names
                ),
                None,
            )
            if match:
                match.relation_data = apply_relationship_mutation(match.relation_data or {}, update)
        await self.db.flush()

    async def _apply_foreshadow_updates(
        self,
        chapter: Chapter,
        updates: dict[str, Any],
    ) -> None:
        for item in updates.get("planted") or []:
            desc = str(item.get("desc") or item.get("description") or "").strip()
            if not desc:
                continue
            existing = await self.db.execute(
                select(Foreshadowing).where(Foreshadowing.book_id == chapter.book_id, Foreshadowing.description == desc)
            )
            if existing.scalar_one_or_none():
                continue
            self.db.add(
                Foreshadowing(
                    book_id=chapter.book_id,
                    description=desc,
                    importance=str(item.get("importance") or "medium"),
                    planted_chapter_id=chapter.id,
                    status="open",
                )
            )
        for item in updates.get("advanced") or []:
            foreshadowing_id = item.get("foreshadowing_id") or item.get("id")
            target = await self._foreshadowing(chapter.book_id, foreshadowing_id)
            if target and target.status == "open":
                target.importance = "high" if target.importance == "medium" else target.importance
        for item in updates.get("resolved") or []:
            target = await self._foreshadowing(chapter.book_id, item)
            if target:
                target.status = "resolved"
                target.resolved_chapter_id = chapter.id
        await self.db.flush()

    async def _foreshadowing(self, book_id: uuid.UUID, raw_id: Any) -> Foreshadowing | None:
        try:
            fid = uuid.UUID(str(raw_id))
        except (TypeError, ValueError):
            return None
        result = await self.db.execute(select(Foreshadowing).where(Foreshadowing.book_id == book_id, Foreshadowing.id == fid))
        return result.scalar_one_or_none()

    async def _llm_mutation(
        self,
        chapter: Chapter,
        result: ChapterGenerateResult,
        runtime_state: dict[str, Any],
        scene_plan: ScenePlan | None,
        beat_plan: BeatPlan | None,
    ) -> dict[str, Any]:
        prompt = render_template(
            PromptTemplate.STATE_MUTATION,
            runtime_state=json.dumps(runtime_state, ensure_ascii=False)[:18000],
            scene_plan=json.dumps(scene_plan.plan_data if scene_plan else {}, ensure_ascii=False),
            beat_plan=json.dumps(beat_plan.plan_data if beat_plan else {}, ensure_ascii=False),
            chapter_title=chapter.title,
            chapter_summary=result.summary,
            chapter_text=(result.content or "")[:16000],
        )
        try:
            resp = await self.router.complete(
                TaskType.CONSISTENCY_CHECK,
                [
                    {"role": "system", "content": "你是叙事状态变更引擎，只输出合法 JSON。"},
                    {"role": "user", "content": prompt},
                ],
                temperature=0.2,
                response_format={"type": "json_object"},
            )
            data = parse_json(resp.content)
            return data if isinstance(data, dict) else {}
        except Exception:
            return {}

    def _fallback_mutation(self, result: ChapterGenerateResult) -> dict[str, Any]:
        return {
            "character_updates": [],
            "relationship_updates": [],
            "timeline_update": {},
            "arc_updates": [{"arc_key": "main", "tension_delta": 3, "chapters_to_payoff_delta": -1}],
            "foreshadow_updates": {
                "planted": [f.model_dump() for f in result.new_foreshadowing],
                "advanced": [],
                "resolved": result.resolved_foreshadowing_ids,
            },
            "runtime_notes": [result.summary] if result.summary else [],
        }

    def _mutation_hash(self, chapter: Chapter, result: ChapterGenerateResult) -> str:
        payload = {
            "chapter_id": str(chapter.id),
            "title": result.title,
            "summary": result.summary,
            "content": result.content,
        }
        raw = json.dumps(payload, ensure_ascii=False, sort_keys=True)
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()

    def _preview_state(self, before_state: dict[str, Any], mutation: dict[str, Any]) -> dict[str, Any]:
        after = deepcopy(before_state)
        by_name = {
            str(c.get("name") or ""): c
            for c in after.get("characters") or []
            if isinstance(c, dict)
        }
        for update in mutation.get("character_updates") or []:
            name = str(update.get("character_name") or update.get("name") or "")
            character = by_name.get(name)
            if character:
                latest = dict(character.get("latest_state") or {})
                latest.update(
                    {
                        k: v
                        for k, v in {
                            "emotion_state": update.get("emotion_state"),
                            "current_goal": update.get("current_goal"),
                            "forbidden_behaviors": update.get("forbidden_behaviors"),
                        }.items()
                        if v not in (None, "", [])
                    }
                )
                character["latest_state"] = latest
        relationships = after.get("relationships") or []
        for update in mutation.get("relationship_updates") or []:
            names = {str(update.get("source") or ""), str(update.get("target") or "")}
            for index, rel in enumerate(relationships):
                if {str(rel.get("source") or ""), str(rel.get("target") or "")} == names:
                    relationships[index] = apply_relationship_mutation(rel, update)
        timeline = dict(after.get("timeline") or {})
        timeline_update = mutation.get("timeline_update") or {}
        day_delta = timeline_update.get("current_day_delta")
        if isinstance(day_delta, int):
            timeline["current_day"] = max(1, int(timeline.get("current_day") or 1) + day_delta)
        for key in ("current_time", "weather", "active_events"):
            if timeline_update.get(key) not in (None, "", []):
                timeline[key] = timeline_update[key]
        if isinstance(timeline_update.get("character_locations"), dict):
            locations = dict(timeline.get("character_locations") or {})
            locations.update(timeline_update["character_locations"])
            timeline["character_locations"] = locations
        after["timeline"] = timeline
        after["foreshadow_updates"] = mutation.get("foreshadow_updates") or {}
        return after

    async def _characters(self, book_id: uuid.UUID) -> list[Character]:
        result = await self.db.execute(select(Character).where(Character.book_id == book_id))
        return list(result.scalars().all())

    async def _latest(self, model: Any, chapter_id: uuid.UUID) -> Any | None:
        result = await self.db.execute(
            select(model).where(model.chapter_id == chapter_id).order_by(model.created_at.desc()).limit(1)
        )
        return result.scalar_one_or_none()
