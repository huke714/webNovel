from __future__ import annotations

from app.services.chapter_diagnosis.plugins.base import PluginContext, merge_dimension_scores
from app.services.chapter_diagnosis.plugins.emotion_curve import EmotionCurvePlugin
from app.services.chapter_diagnosis.plugins.payoff_heatmap import PayoffHeatmapPlugin
from webnovel_shared.schemas import DiagnosisInsight, DiagnosisMetrics

DEFAULT_PLUGINS = [
    EmotionCurvePlugin(),
    PayoffHeatmapPlugin(),
]


def run_diagnosis_plugins(ctx: PluginContext) -> tuple[list[DiagnosisInsight], DiagnosisMetrics]:
    insights: list[DiagnosisInsight] = []
    for plugin in DEFAULT_PLUGINS:
        try:
            result = plugin.run(ctx)
            if result:
                insights.append(result)
        except Exception:
            continue
    metrics = DiagnosisMetrics()
    return insights, metrics


def enrich_metrics_with_insights(
    metrics: DiagnosisMetrics, insights: list[DiagnosisInsight]
) -> DiagnosisMetrics:
    scores = merge_dimension_scores(metrics, insights)
    if scores:
        metrics.dimension_scores = scores
    return metrics
