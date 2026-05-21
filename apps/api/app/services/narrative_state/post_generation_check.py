from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import BeatPlan, Chapter, ConsistencyReport, ScenePlan
from app.services.narrative_state.event_log import NarrativeStateEventLog, stable_state_hash
from webnovel_shared.schemas import ChapterGenerateResult


class PostGenerationConsistencyCheck:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def validate(self, chapter: Chapter, result: ChapterGenerateResult) -> ConsistencyReport:
        scene_plan = await self._latest(ScenePlan, chapter.id)
        beat_plan = await self._latest(BeatPlan, chapter.id)
        issues = self._issues(result.content or "", scene_plan.plan_data if scene_plan else {}, beat_plan.plan_data if beat_plan else {})
        status = "blocking" if any(i.get("severity") == "block" for i in issues) else "passed"
        report_data = {
            "chapter_order": chapter.order_index,
            "issues": issues,
            "status": status,
            "passed": status != "blocking",
            "generation_mode": "post_generation_guard",
        }
        report = ConsistencyReport(
            book_id=chapter.book_id,
            chapter_id=chapter.id,
            chapter_order=chapter.order_index,
            report_data=report_data,
            status=status,
            source="post_generation",
            runtime_hash="",
            scene_plan_hash=stable_state_hash(scene_plan.plan_data if scene_plan else {}),
            beat_plan_hash=stable_state_hash(beat_plan.plan_data if beat_plan else {}),
        )
        self.db.add(report)
        await self.db.flush()
        await NarrativeStateEventLog(self.db).record_event(
            book_id=chapter.book_id,
            chapter_id=chapter.id,
            chapter_order=chapter.order_index,
            event_type="post_generation_check",
            source="post_generation_check",
            payload=report_data,
            before_state={"content_hash": stable_state_hash({"content": result.content})},
            after_state={"status": status, "issue_count": len(issues)},
            status=status,
        )
        return report

    def _issues(self, content: str, scene_plan: dict[str, Any], beat_plan: dict[str, Any]) -> list[dict[str, Any]]:
        issues: list[dict[str, Any]] = []
        if not content.strip():
            return [
                {
                    "severity": "block",
                    "category": "post_generation.empty_content",
                    "message": "生成正文为空，不能进入状态变更",
                    "suggestion": "重新生成正文",
                    "source": "deterministic",
                }
            ]
        scenes = scene_plan.get("scenes") or []
        beats = beat_plan.get("beats") or []
        if scenes and not beats:
            issues.append(
                {
                    "severity": "block",
                    "category": "post_generation.missing_beats",
                    "message": "存在 Scene Plan 但没有 Beat Plan，不能确认正文遵守节拍",
                    "suggestion": "先重规划 Beat，再重新生成正文",
                    "source": "deterministic",
                }
            )
        for scene in scenes:
            location = str(scene.get("location") or "")
            if location and location != "未定地点" and location not in content:
                issues.append(
                    {
                        "severity": "warn",
                        "category": "post_generation.scene_location_missing",
                        "message": f"正文未明显呈现场景地点「{location}」",
                        "suggestion": "补写场景落点，避免 Scene Plan 与正文脱节",
                        "source": "deterministic",
                    }
                )
            participants = [str(p) for p in scene.get("participants") or [] if str(p)]
            missing = [name for name in participants if name not in content]
            if missing:
                issues.append(
                    {
                        "severity": "block",
                        "category": "post_generation.participant_missing",
                        "message": f"正文未出现 Scene 参与者：{', '.join(missing)}",
                        "suggestion": "重写正文或调整 Scene Plan",
                        "source": "deterministic",
                    }
                )
        return issues

    async def _latest(self, model: Any, chapter_id: uuid.UUID) -> Any | None:
        result = await self.db.execute(
            select(model).where(model.chapter_id == chapter_id).order_by(model.created_at.desc()).limit(1)
        )
        return result.scalar_one_or_none()
