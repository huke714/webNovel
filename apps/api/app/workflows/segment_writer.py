"""Segmented chapter generation: one LLM call per scene."""

from __future__ import annotations

import json
import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import BeatPlan, Chapter, ScenePlan
from app.workflows.output_normalizer import parse_json
from webnovel_model_router import ModelRouter
from webnovel_prompts import PromptTemplate, render_template
from webnovel_shared.constants import TaskType


def merge_segment_prose(segments: list[dict[str, Any]]) -> str:
    parts = [str(s.get("content") or "").strip() for s in segments if s.get("content")]
    return "\n\n".join(p for p in parts if p)


async def write_chapter_segments(
    db: AsyncSession,
    router: ModelRouter,
    chapter_id: uuid.UUID,
    *,
    narrative_context: dict[str, str],
    contract_extra: dict[str, Any] | None = None,
) -> tuple[str, list[dict[str, Any]]]:
    chapter = (
        await db.execute(select(Chapter).where(Chapter.id == chapter_id))
    ).scalar_one()
    scene_plan = (
        await db.execute(
            select(ScenePlan)
            .where(ScenePlan.chapter_id == chapter_id)
            .order_by(ScenePlan.created_at.desc())
            .limit(1)
        )
    ).scalar_one_or_none()
    beat_plan = (
        await db.execute(
            select(BeatPlan)
            .where(BeatPlan.chapter_id == chapter_id)
            .order_by(BeatPlan.created_at.desc())
            .limit(1)
        )
    ).scalar_one_or_none()
    scenes = (scene_plan.plan_data or {}).get("scenes") if scene_plan else []
    beats_by_scene: dict[str, list[dict[str, Any]]] = {}
    for beat in (beat_plan.plan_data or {}).get("beats") if beat_plan else []:
        if isinstance(beat, dict):
            beats_by_scene.setdefault(str(beat.get("scene_id") or ""), []).append(beat)

    contract_block = render_template(
        PromptTemplate.CHAPTER_PLAN_CONTRACT,
        protagonist_name=(contract_extra or {}).get("protagonist_name", ""),
        resolve_foreshadowing_ids=(contract_extra or {}).get("resolve_foreshadowing_ids") or [],
        scene_plan=narrative_context.get("scene_plan", ""),
        beat_plan=narrative_context.get("beat_plan", ""),
        gate_report=narrative_context.get("gate_report", ""),
    )
    segments: list[dict[str, Any]] = []
    for scene in scenes:
        if not isinstance(scene, dict):
            continue
        sid = str(scene.get("scene_id") or "")
        prompt = render_template(
            PromptTemplate.CHAPTER_SEGMENT,
            scene=scene,
            beats=beats_by_scene.get(sid, []),
            contract_block=contract_block,
        )
        resp = await router.complete(
            TaskType.CHAPTER_GENERATE,
            [
                {"role": "system", "content": "只输出合法 JSON。"},
                {"role": "user", "content": prompt},
            ],
            temperature=0.75,
            response_format={"type": "json_object"},
        )
        data = parse_json(resp.content)
        if isinstance(data, dict):
            data.setdefault("scene_id", sid)
            segments.append(data)
    content = merge_segment_prose(segments)
    return content, segments
