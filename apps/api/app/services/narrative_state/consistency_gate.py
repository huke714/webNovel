from __future__ import annotations

import json
import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import BeatPlan, Chapter, ConsistencyReport, ScenePlan
from app.services.narrative_state.arc_engine import validate_arc_rhythm
from app.services.narrative_state.character_machine import validate_character_behavior
from app.services.narrative_state.event_log import NarrativeStateEventLog, stable_state_hash
from app.services.narrative_state.relationship_engine import validate_relationship_actions
from app.services.narrative_state.timeline_engine import validate_timeline
from app.services.narrative_state.world_validator import validate_scene_beat_integrity, validate_world_rules
from app.services.router_factory import get_model_router
from app.workflows.output_normalizer import parse_json
from webnovel_model_router import ModelRouter
from webnovel_prompts import PromptTemplate, render_template
from webnovel_shared.constants import TaskType


class ConsistencyGate:
    def __init__(self, db: AsyncSession, router: ModelRouter | None = None):
        self.db = db
        self.router = router or get_model_router()

    async def validate(
        self,
        chapter_id: uuid.UUID,
        runtime_state: dict[str, Any],
        scene_plan: ScenePlan,
        beat_plan: BeatPlan,
        *,
        force: bool = False,
    ) -> ConsistencyReport:
        chapter = await self._chapter(chapter_id)
        runtime_hash = stable_state_hash(runtime_state)
        scene_hash = stable_state_hash(scene_plan.plan_data)
        beat_hash = stable_state_hash(beat_plan.plan_data)
        if not force:
            latest = await self.latest(chapter_id, runtime_hash, scene_hash, beat_hash)
            if latest:
                return latest
        report_data = await self._build_report(chapter, runtime_state, scene_plan.plan_data, beat_plan.plan_data)
        status = "blocking" if any(i.get("severity") == "block" for i in report_data.get("issues") or []) else "passed"
        report_data["status"] = status
        report_data["passed"] = status != "blocking"
        if status == "blocking":
            report_data.setdefault("generation_mode", "guarded")
            report_data.setdefault("downgrade_strategy", "按 Gate 建议局部重规划，正文生成时强制规避阻断项")
        else:
            report_data.setdefault("generation_mode", "normal")
        report = ConsistencyReport(
            book_id=chapter.book_id,
            chapter_id=chapter.id,
            chapter_order=chapter.order_index,
            report_data=report_data,
            status=status,
            source="gate",
            runtime_hash=runtime_hash,
            scene_plan_hash=scene_hash,
            beat_plan_hash=beat_hash,
        )
        self.db.add(report)
        await self.db.flush()
        report_data["runtime_hash"] = runtime_hash
        report_data["scene_plan_hash"] = scene_hash
        report_data["beat_plan_hash"] = beat_hash
        await NarrativeStateEventLog(self.db).record_event(
            book_id=chapter.book_id,
            chapter_id=chapter.id,
            chapter_order=chapter.order_index,
            event_type="gate",
            source="consistency_gate",
            payload=report_data,
            before_state={"runtime_hash": runtime_hash, "scene_plan_hash": scene_hash, "beat_plan_hash": beat_hash},
            after_state={"status": status, "issue_count": len(report_data.get("issues") or [])},
            status=status,
        )
        return report

    async def latest(
        self,
        chapter_id: uuid.UUID,
        runtime_hash: str | None = None,
        scene_plan_hash: str | None = None,
        beat_plan_hash: str | None = None,
    ) -> ConsistencyReport | None:
        query = select(ConsistencyReport).where(ConsistencyReport.chapter_id == chapter_id, ConsistencyReport.source == "gate")
        if runtime_hash and scene_plan_hash and beat_plan_hash:
            query = query.where(
                ConsistencyReport.runtime_hash == runtime_hash,
                ConsistencyReport.scene_plan_hash == scene_plan_hash,
                ConsistencyReport.beat_plan_hash == beat_plan_hash,
            )
        result = await self.db.execute(query.order_by(ConsistencyReport.created_at.desc()).limit(1))
        return result.scalar_one_or_none()

    async def _build_report(
        self,
        chapter: Chapter,
        runtime_state: dict[str, Any],
        scene_plan: dict[str, Any],
        beat_plan: dict[str, Any],
    ) -> dict[str, Any]:
        issues = validate_timeline(scene_plan, runtime_state.get("timeline") or {})
        issues.extend(validate_character_behavior(runtime_state, scene_plan))
        issues.extend(validate_relationship_actions(runtime_state, scene_plan))
        issues.extend(validate_arc_rhythm(runtime_state, scene_plan))
        issues.extend(validate_world_rules(runtime_state, scene_plan, beat_plan))
        issues.extend(validate_scene_beat_integrity(runtime_state, scene_plan, beat_plan))
        issues.extend(self._relationship_issues(runtime_state, scene_plan))
        if not beat_plan.get("beats"):
            issues.append(
                {
                    "severity": "block",
                    "category": "beat.empty",
                    "message": "Beat Plan 为空，无法保证动作链连续",
                    "suggestion": "重新生成 Beat Plan",
                    "source": "deterministic",
                }
            )
        llm_report = await self._llm_validate(runtime_state, scene_plan, beat_plan)
        for item in llm_report.get("issues") or []:
            if isinstance(item, dict):
                issues.append({**item, "source": item.get("source") or "llm"})
        return {
            "chapter_order": chapter.order_index,
            "issues": issues,
            "rewrite_instructions": llm_report.get("rewrite_instructions") or [],
            "downgrade_strategy": llm_report.get("downgrade_strategy") or "",
        }

    def _relationship_issues(
        self,
        runtime_state: dict[str, Any],
        scene_plan: dict[str, Any],
    ) -> list[dict[str, Any]]:
        issues: list[dict[str, Any]] = []
        rels = runtime_state.get("relationships") or []
        hostile_pairs = {
            tuple(sorted([r.get("source", ""), r.get("target", "")]))
            for r in rels
            if int(r.get("hostility") or 0) >= 75
        }
        for scene in scene_plan.get("scenes") or []:
            participants = [str(p) for p in scene.get("participants") or []]
            for idx, left in enumerate(participants):
                for right in participants[idx + 1 :]:
                    if tuple(sorted([left, right])) in hostile_pairs and "合作" in str(scene.get("goal", "")):
                        issues.append(
                            {
                                "severity": "warn",
                                "category": "relationship.hostile_collaboration",
                                "message": f"{left} 与 {right} 敌意较高，本场景合作需要铺垫",
                                "suggestion": "增加利益交换、第三方压力或试探节拍",
                                "source": "deterministic",
                            }
                        )
        return issues

    async def _llm_validate(
        self,
        runtime_state: dict[str, Any],
        scene_plan: dict[str, Any],
        beat_plan: dict[str, Any],
    ) -> dict[str, Any]:
        prompt = render_template(
            PromptTemplate.STATE_VALIDATION,
            runtime_state=json.dumps(runtime_state, ensure_ascii=False)[:20000],
            scene_plan=json.dumps(scene_plan, ensure_ascii=False),
            beat_plan=json.dumps(beat_plan, ensure_ascii=False),
        )
        try:
            resp = await self.router.complete(
                TaskType.CONSISTENCY_CHECK,
                [{"role": "user", "content": prompt}],
                temperature=0.2,
                response_format={"type": "json_object"},
            )
            data = parse_json(resp.content)
            return data if isinstance(data, dict) else {}
        except Exception:
            return {}

    async def _chapter(self, chapter_id: uuid.UUID) -> Chapter:
        result = await self.db.execute(select(Chapter).where(Chapter.id == chapter_id))
        return result.scalar_one()
