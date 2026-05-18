"""Polish L1-L4 and analytics."""

from __future__ import annotations

import re
import uuid

from diff_match_patch import diff_match_patch
from sqlalchemy.ext.asyncio import AsyncSession
from webnovel_prompts import render_template
from webnovel_shared.constants import PolishLevel, TaskType
from webnovel_shared.schemas import ChapterAnalytics, PolishRequest, PolishResult
from webnovel_model_router import ModelRouter

from app.config import get_settings
from app.services.quality_evaluator import QualityEvaluator


class PolishService:
    def __init__(self, db: AsyncSession, router: ModelRouter | None = None):
        self.db = db
        settings = get_settings()
        self.router = router or ModelRouter(settings.resolved_model_config_path())
        self.evaluator = QualityEvaluator(self.router)

    async def polish(self, req: PolishRequest) -> PolishResult:
        if req.level == PolishLevel.L1:
            polished = self._l1_rules(req.text)
        else:
            task_map = {
                PolishLevel.L2: TaskType.POLISH_L2,
                PolishLevel.L3: TaskType.POLISH_L3,
                PolishLevel.L4: TaskType.POLISH_L4,
            }
            prompt = render_template(
                "polish.j2",
                level=req.level.value,
                text=req.text,
                target_style=req.target_style or "白金大神风",
            )
            resp = await self.router.complete(
                task_map[req.level],
                [{"role": "user", "content": prompt}],
                temperature=0.6,
            )
            polished = resp.content.strip()

        dmp = diff_match_patch()
        diffs = dmp.diff_main(req.text, polished)
        dmp.diff_cleanupSemantic(diffs)
        diff_ops = [{"op": op, "text": t} for op, t in diffs]
        return PolishResult(original=req.text, polished=polished, diff_ops=diff_ops)

    def _l1_rules(self, text: str) -> str:
        """Basic fixes without LLM when possible."""
        text = text.replace("。。", "。").replace("，，", "，")
        text = re.sub(r" {2,}", " ", text)
        paragraphs = [p.strip() for p in re.split(r"\n+", text) if p.strip()]
        return "\n\n".join(paragraphs)

    async def analytics(self, chapter_id: uuid.UUID, text: str) -> ChapterAnalytics:
        report = await self.evaluator.llm_evaluate(text, chapter_id=chapter_id)
        shuang = self.evaluator.rule_shuangdian_density(text)
        emotion = self.evaluator.rule_emotion_curve(text)
        chunk_size = 800
        density_curve = []
        for i in range(0, len(text), chunk_size):
            chunk = text[i : i + chunk_size]
            d = self.evaluator.rule_shuangdian_density(chunk)
            density_curve.append({"offset": i, "score": d.score, "passed": d.passed})
        slow = [{"offset": i * chunk_size, "reason": "爽点密度偏低"} for i, d in enumerate(density_curve) if not d.passed]
        return ChapterAnalytics(
            chapter_id=chapter_id,
            readability_score=report.overall_score,
            shuangdian_density=density_curve,
            emotion_curve=[{"dimension": emotion.dimension, "score": emotion.score}],
            slow_sections=slow[:5],
        )
