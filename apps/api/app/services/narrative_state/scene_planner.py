from __future__ import annotations

import json
import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Book, Chapter, ScenePlan
from app.services.router_factory import get_model_router
from app.workflows.output_normalizer import parse_json
from webnovel_model_router import ModelRouter
from webnovel_prompts import PromptTemplate, render_template
from webnovel_shared.constants import TaskType


def _ensure_scene_timeline_indices(plan_data: dict[str, Any]) -> None:
    for idx, scene in enumerate(plan_data.get("scenes") or [], start=1):
        if isinstance(scene, dict) and scene.get("timeline_index") is None:
            scene["timeline_index"] = idx


def fallback_scene_plan(chapter: Chapter, runtime_state: dict[str, Any]) -> dict[str, Any]:
    outline = chapter.outline_snapshot or {}
    events = outline.get("core_events") or []
    if not events and outline.get("core_event"):
        events = [outline["core_event"]]
    if not events:
        events = [outline.get("conflict") or chapter.title or "推进本章核心事件"]
    timeline = runtime_state.get("timeline") or {}
    default_location = next(iter((timeline.get("character_locations") or {}).values()), "未定地点")
    protagonist = (runtime_state.get("book") or {}).get("protagonist_name") or ""
    scenes = []
    for index, event in enumerate(events[:4], start=1):
        scenes.append(
            {
                "scene_id": f"scene_{index:02d}",
                "timeline_index": index,
                "location": default_location,
                "goal": str(event),
                "conflict": outline.get("conflict") or str(event),
                "emotion_peak": (outline.get("emotion_curve") or ["压迫"])[min(index - 1, len(outline.get("emotion_curve") or ["压迫"]) - 1)],
                "participants": [p for p in [protagonist] if p],
                "expected_state_change": {
                    "arc": outline.get("gain") or "",
                    "hook": outline.get("hook") or "",
                },
            }
        )
    payload = {"chapter_order": chapter.order_index, "scenes": scenes, "warnings": []}
    _ensure_scene_timeline_indices(payload)
    return payload


class ScenePlanner:
    def __init__(self, db: AsyncSession, router: ModelRouter | None = None):
        self.db = db
        self.router = router or get_model_router()

    async def plan(
        self,
        chapter_id: uuid.UUID,
        runtime_state: dict[str, Any],
        *,
        force: bool = False,
    ) -> ScenePlan:
        chapter = await self._chapter(chapter_id)
        if not force:
            latest = await self.latest(chapter_id)
            if latest:
                return latest
        book = await self._book(chapter.book_id)
        payload = await self._llm_plan(book, chapter, runtime_state)
        scene_plan = ScenePlan(
            book_id=chapter.book_id,
            chapter_id=chapter.id,
            plan_data=payload,
            status="planned",
        )
        self.db.add(scene_plan)
        await self.db.flush()
        return scene_plan

    async def latest(self, chapter_id: uuid.UUID) -> ScenePlan | None:
        result = await self.db.execute(
            select(ScenePlan)
            .where(ScenePlan.chapter_id == chapter_id)
            .order_by(ScenePlan.created_at.desc())
            .limit(1)
        )
        return result.scalar_one_or_none()

    async def _llm_plan(self, book: Book, chapter: Chapter, runtime_state: dict[str, Any]) -> dict[str, Any]:
        prompt = render_template(
            PromptTemplate.SCENE_PLAN,
            chapter_order=chapter.order_index,
            runtime_state=json.dumps(runtime_state, ensure_ascii=False)[:20000],
            outline=json.dumps(chapter.outline_snapshot or {}, ensure_ascii=False),
        )
        try:
            resp = await self.router.complete(
                TaskType.CHAPTER_GENERATE,
                [
                    {"role": "system", "content": "你是长篇小说场景规划器，只输出合法 JSON。"},
                    {"role": "user", "content": prompt},
                ],
                temperature=0.25,
                response_format={"type": "json_object"},
            )
            data = parse_json(resp.content)
            if isinstance(data, dict) and isinstance(data.get("scenes"), list) and data["scenes"]:
                data.setdefault("chapter_order", chapter.order_index)
                data.setdefault("warnings", [])
                _ensure_scene_timeline_indices(data)
                return data
        except Exception:
            pass
        return fallback_scene_plan(chapter, runtime_state)

    async def _chapter(self, chapter_id: uuid.UUID) -> Chapter:
        result = await self.db.execute(select(Chapter).where(Chapter.id == chapter_id))
        return result.scalar_one()

    async def _book(self, book_id: uuid.UUID) -> Book:
        result = await self.db.execute(select(Book).where(Book.id == book_id))
        return result.scalar_one()
