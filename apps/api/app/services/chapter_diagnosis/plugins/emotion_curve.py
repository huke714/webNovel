"""Emotion / tension curve plugin from outline + text segments."""

from __future__ import annotations

import re

from app.services.pace_engine import CONFLICT_PATTERNS, HOOK_PATTERNS
from app.services.chapter_diagnosis.plugins.base import PluginContext
from webnovel_shared.schemas import DiagnosisInsight


def _segment_scores(text: str, segments: int = 8) -> list[dict]:
    plain = re.sub(r"\s+", "", text or "")
    if not plain:
        return [{"index": i, "value": 0.0} for i in range(segments)]
    chunk = max(len(plain) // segments, 1)
    series: list[dict] = []
    for i in range(segments):
        start = i * chunk
        end = start + chunk if i < segments - 1 else len(plain)
        part = plain[start:end]
        if not part:
            series.append({"index": i, "value": 0.0})
            continue
        conflict = sum(len(re.findall(p, part)) for p in CONFLICT_PATTERNS)
        hook = sum(len(re.findall(p, part)) for p in HOOK_PATTERNS)
        value = min(1.0, (conflict * 0.12 + hook * 0.08))
        series.append({"index": i, "value": round(value, 3)})
    return series


class EmotionCurvePlugin:
    id = "emotion_curve"

    def run(self, ctx: PluginContext) -> DiagnosisInsight | None:
        series = _segment_scores(ctx.chapter_text)
        planned = ctx.outline_emotion_curve or []
        avg = sum(p["value"] for p in series) / max(len(series), 1)
        flat_span = max(range(len(series)), key=lambda i: series[i]["value"], default=0)
        summary = f"正文平均张力 {avg:.2f}"
        if planned:
            summary += f"；大纲情绪：{' → '.join(planned[:4])}"
        if series[flat_span]["value"] < 0.15 and len(ctx.chapter_text) > 1200:
            summary += "；中段存在情绪低谷，可考虑插入冲突升级或信息差。"
        return DiagnosisInsight(
            plugin_id=self.id,
            title="情绪曲线",
            dimension="pacing",
            summary=summary,
            data={"series": series, "planned": planned, "avg": avg},
        )
