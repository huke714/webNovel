"""Rule engine + LLM judge for 好文章标准."""

from __future__ import annotations

import json
import re
import uuid
from typing import Any

from webnovel_prompts import render_template
from webnovel_shared.constants import QualityDimension, TaskType
from webnovel_shared.schemas import DimensionScore, QualityReport
from webnovel_model_router import ModelRouter

from app.config import get_settings

SHUANGDIAN_PATTERNS = [
    r"震惊",
    r"没想到",
    r"竟然",
    r"打脸",
    r"突破",
    r"实力",
    r"反转",
    r"收获",
    r"碾压",
    r"目瞪口呆",
]


class QualityEvaluator:
    def __init__(self, router: ModelRouter | None = None):
        settings = get_settings()
        self.router = router or ModelRouter(settings.resolved_model_config_path())

    def rule_shuangdian_density(self, text: str) -> DimensionScore:
        """每800字至少1个小爽点."""
        length = max(len(text), 1)
        count = sum(len(re.findall(p, text)) for p in SHUANGDIAN_PATTERNS)
        expected = max(1, length // 800)
        score = min(10.0, (count / expected) * 10) if expected else 0
        passed = count >= expected
        return DimensionScore(
            dimension=QualityDimension.SHUANGDIAN_DENSITY,
            score=round(score, 1),
            details=f"检测到约{count}处爽点信号，期望≥{expected}（{length}字）",
            passed=passed,
        )

    def rule_ending_hook(self, text: str) -> DimensionScore:
        tail = text[-300:] if len(text) > 300 else text
        hooks = ["？", "！", "然而", "不料", "竟然", "忽然", "就在这时", "下一章", "究竟"]
        found = [h for h in hooks if h in tail]
        score = min(10.0, len(found) * 2.5) if found else 3.0
        return DimensionScore(
            dimension=QualityDimension.ENDING_HOOK,
            score=round(score, 1),
            details=f"章末钩子信号：{', '.join(found) or '较弱'}",
            passed=len(found) >= 1,
        )

    def rule_emotion_curve(self, text: str, expected_curve: list[str] | None = None) -> DimensionScore:
        """压抑段不超过500字（启发式：连续无爽点段落）."""
        paragraphs = [p.strip() for p in re.split(r"\n+", text) if p.strip()]
        max_flat = 0
        current = 0
        for p in paragraphs:
            has_hit = any(re.search(pat, p) for pat in SHUANGDIAN_PATTERNS)
            if has_hit:
                current = 0
            else:
                current += len(p)
                max_flat = max(max_flat, current)
        passed = max_flat <= 500
        score = 10.0 if passed else max(3.0, 10 - (max_flat - 500) / 200)
        return DimensionScore(
            dimension=QualityDimension.EMOTION_CURVE,
            score=round(score, 1),
            details=f"最长无爽点连续段落约{max_flat}字",
            passed=passed,
        )

    async def llm_evaluate(
        self,
        chapter_text: str,
        *,
        style_constraints: str = "",
        character_cards: str = "",
        chapter_id: uuid.UUID | None = None,
    ) -> QualityReport:
        rule_dims = [
            self.rule_shuangdian_density(chapter_text),
            self.rule_ending_hook(chapter_text),
            self.rule_emotion_curve(chapter_text),
        ]
        prompt = render_template(
            "quality_eval.j2",
            chapter_text=chapter_text,
            style_constraints=style_constraints,
            character_cards=character_cards,
        )
        try:
            resp = await self.router.complete(
                TaskType.QUALITY_EVAL,
                [{"role": "user", "content": prompt}],
                temperature=0.3,
            )
            data = _parse_json(resp.content)
            llm_dims = [
                DimensionScore(
                    dimension=d.get("dimension", "unknown"),
                    score=float(d.get("score", 0)),
                    details=d.get("details", ""),
                    passed=d.get("passed", True),
                )
                for d in data.get("dimensions", [])
            ]
            all_dims = rule_dims + llm_dims
            overall = float(data.get("overall_score", 0)) or (
                sum(d.score for d in all_dims) / max(len(all_dims), 1)
            )
            return QualityReport(
                chapter_id=chapter_id,
                overall_score=round(overall, 1),
                dimensions=all_dims,
                suggestions=data.get("suggestions", []),
            )
        except Exception:
            overall = sum(d.score for d in rule_dims) / len(rule_dims)
            return QualityReport(
                chapter_id=chapter_id,
                overall_score=round(overall, 1),
                dimensions=rule_dims,
                suggestions=["LLM评估不可用，仅返回规则引擎结果"],
            )


def _parse_json(text: str) -> dict[str, Any]:
    text = text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```\w*\n?", "", text)
        text = re.sub(r"\n?```$", "", text)
    return json.loads(text)
