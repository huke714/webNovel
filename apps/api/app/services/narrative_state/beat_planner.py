from __future__ import annotations

import json
import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import BeatPlan, Chapter, ScenePlan
from app.services.router_factory import get_model_router
from app.workflows.output_normalizer import parse_json
from webnovel_model_router import ModelRouter
from webnovel_prompts import PromptTemplate, render_template
from webnovel_shared.constants import TaskType


def _ensure_scene_timeline_indices(plan_data: dict[str, Any]) -> None:
    for idx, scene in enumerate(plan_data.get("scenes") or [], start=1):
        if isinstance(scene, dict) and scene.get("timeline_index") is None:
            scene["timeline_index"] = idx


def _ensure_beat_timeline_indices(plan_data: dict[str, Any], scene_plan: dict[str, Any]) -> None:
    scene_indices = {
        str(s.get("scene_id") or ""): int(s.get("timeline_index") or i)
        for i, s in enumerate(scene_plan.get("scenes") or [], start=1)
        if isinstance(s, dict)
    }
    for beat in plan_data.get("beats") or []:
        if not isinstance(beat, dict):
            continue
        if beat.get("timeline_index") is None:
            sid = str(beat.get("scene_id") or "")
            beat["timeline_index"] = scene_indices.get(sid, beat.get("index") or 1)


def fallback_beat_plan(chapter: Chapter, scene_plan: dict[str, Any]) -> dict[str, Any]:
    _ensure_scene_timeline_indices(scene_plan)
    beats = []
    for scene in scene_plan.get("scenes") or []:
        scene_id = scene.get("scene_id") or "scene_01"
        tidx = scene.get("timeline_index") or len(beats) + 1
        goal = scene.get("goal") or "推进目标"
        conflict = scene.get("conflict") or "制造冲突"
        for beat, purpose, delta in [
            (f"进入场景并明确目标：{goal}", "建立行动方向", {}),
            (f"冲突爆发：{conflict}", "制造压力", {}),
            ("角色做出选择并留下后果", "推进状态变化", scene.get("expected_state_change") or {}),
        ]:
            beats.append(
                {
                    "scene_id": scene_id,
                    "timeline_index": tidx,
                    "index": len(beats) + 1,
                    "beat": beat,
                    "purpose": purpose,
                    "state_delta_hint": delta,
                }
            )
    payload = {"chapter_order": chapter.order_index, "beats": beats, "warnings": []}
    _ensure_beat_timeline_indices(payload, scene_plan)
    return payload


class BeatPlanner:
    def __init__(self, db: AsyncSession, router: ModelRouter | None = None):
        self.db = db
        self.router = router or get_model_router()

    async def plan(
        self,
        chapter_id: uuid.UUID,
        runtime_state: dict[str, Any],
        scene_plan: ScenePlan,
        *,
        force: bool = False,
    ) -> BeatPlan:
        chapter = await self._chapter(chapter_id)
        if not force:
            latest = await self.latest(chapter_id)
            if latest:
                return latest
        payload = await self._llm_plan(chapter, runtime_state, scene_plan.plan_data or {})
        beat_plan = BeatPlan(
            book_id=chapter.book_id,
            chapter_id=chapter.id,
            scene_plan_id=scene_plan.id,
            plan_data=payload,
            status="planned",
        )
        self.db.add(beat_plan)
        await self.db.flush()
        return beat_plan

    async def latest(self, chapter_id: uuid.UUID) -> BeatPlan | None:
        result = await self.db.execute(
            select(BeatPlan)
            .where(BeatPlan.chapter_id == chapter_id)
            .order_by(BeatPlan.created_at.desc())
            .limit(1)
        )
        return result.scalar_one_or_none()

    async def _llm_plan(
        self,
        chapter: Chapter,
        runtime_state: dict[str, Any],
        scene_plan: dict[str, Any],
    ) -> dict[str, Any]:
        prompt = render_template(
            PromptTemplate.BEAT_PLAN,
            scene_plan=json.dumps(scene_plan, ensure_ascii=False),
            runtime_state=json.dumps(runtime_state, ensure_ascii=False)[:20000],
        )
        try:
            resp = await self.router.complete(
                TaskType.CHAPTER_GENERATE,
                [
                    {"role": "system", "content": "你是长篇小说节拍规划器，只输出合法 JSON。"},
                    {"role": "user", "content": prompt},
                ],
                temperature=0.25,
                response_format={"type": "json_object"},
            )
            data = parse_json(resp.content)
            if isinstance(data, dict) and isinstance(data.get("beats"), list) and data["beats"]:
                data.setdefault("chapter_order", chapter.order_index)
                data.setdefault("warnings", [])
                _ensure_beat_timeline_indices(data, scene_plan)
                return data
        except Exception:
            pass
        return fallback_beat_plan(chapter, scene_plan)

    async def _chapter(self, chapter_id: uuid.UUID) -> Chapter:
        result = await self.db.execute(select(Chapter).where(Chapter.id == chapter_id))
        return result.scalar_one()
