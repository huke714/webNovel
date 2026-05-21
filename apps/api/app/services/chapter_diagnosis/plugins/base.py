from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Protocol

from webnovel_shared.schemas import ChapterCard, DiagnosisInsight, DiagnosisMetrics, NovelConfig


@dataclass
class PluginContext:
    chapter_text: str
    outline_emotion_curve: list[str]
    chapter_card: ChapterCard
    config: NovelConfig
    pack_weights: dict[str, float]
    order_index: int


class DiagnosisPlugin(Protocol):
    id: str

    def run(self, ctx: PluginContext) -> DiagnosisInsight | None: ...


def merge_dimension_scores(
    metrics: DiagnosisMetrics, insights: list[DiagnosisInsight]
) -> dict[str, float]:
    scores = dict(metrics.dimension_scores or {})
    for insight in insights:
        series = insight.data.get("series") if isinstance(insight.data, dict) else None
        if isinstance(series, list) and series:
            avg = sum(float(p.get("value", 0)) for p in series if isinstance(p, dict)) / len(series)
            scores[insight.dimension] = round(avg * 100, 1)
    return scores
