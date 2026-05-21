"""Shuangdian / payoff density heatmap by text segment."""

from __future__ import annotations

import re

from app.services.chapter_diagnosis.plugins.base import PluginContext
from webnovel_shared.schemas import DiagnosisInsight


def _heatmap(text: str, keywords: list[str], buckets: int = 10) -> list[dict]:
    plain = (text or "").strip()
    if not plain:
        return [{"bucket": i, "intensity": 0.0} for i in range(buckets)]
    size = max(len(plain) // buckets, 1)
    kws = [k for k in keywords if k]
    series: list[dict] = []
    for i in range(buckets):
        start = i * size
        end = start + size if i < buckets - 1 else len(plain)
        chunk = plain[start:end]
        hits = sum(chunk.count(kw) for kw in kws)
        intensity = min(1.0, hits / 3.0) if kws else 0.0
        series.append({"bucket": i, "intensity": round(intensity, 3), "label": f"{start}-{end}"})
    return series


class PayoffHeatmapPlugin:
    id = "payoff_heatmap"

    def run(self, ctx: PluginContext) -> DiagnosisInsight | None:
        keywords = list(ctx.config.shuangdian or []) + [ctx.chapter_card.shuangdian]
        series = _heatmap(ctx.chapter_text, keywords)
        peak = max(series, key=lambda x: x["intensity"])
        total = sum(s["intensity"] for s in series)
        summary = f"爽点热力峰值在第 {peak['bucket'] + 1} 段（强度 {peak['intensity']:.2f}）"
        if total < 0.8:
            summary += "；整体爽点偏稀疏，建议在冲突后补收益兑现。"
        return DiagnosisInsight(
            plugin_id=self.id,
            title="爽点热力图",
            dimension="payoff",
            summary=summary,
            data={"series": series, "keywords": [k for k in keywords if k][:6]},
        )
