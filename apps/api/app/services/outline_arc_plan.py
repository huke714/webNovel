"""解析用户输入的分阶段章节规划（如 1~30章：主题）。"""

from __future__ import annotations

import re
from dataclasses import dataclass

# 1~30章：主题 / 30-80章:主题 / 第1章至第30章：主题（行首或换行后）
_ARC_LINE = re.compile(
    r"(?:^|\n)\s*(?:第)?(\d+)\s*[~～\-—至到]\s*(?:第)?(\d+)\s*章?\s*[：:]\s*(.+?)\s*(?=\n|$)",
    re.MULTILINE,
)

# 从正文中移除已解析的阶段行，避免重复喂给模型
_ARC_STRIP = re.compile(
    r"(?:^|\n)\s*(?:第)?\d+\s*[~～\-—至到]\s*(?:第)?\d+\s*章?\s*[：:][^\n]*",
    re.MULTILINE,
)


@dataclass(frozen=True)
class ChapterArc:
    start: int
    end: int
    theme: str

    @property
    def chapter_count(self) -> int:
        return max(0, self.end - self.start + 1)


def parse_chapter_arcs(text: str) -> list[ChapterArc]:
    """从用户反馈中解析分阶段规划。"""
    arcs: list[ChapterArc] = []
    for m in _ARC_LINE.finditer(text or ""):
        start, end = int(m.group(1)), int(m.group(2))
        theme = (m.group(3) or "").strip()
        if start < 1 or end < start or not theme:
            continue
        arcs.append(ChapterArc(start=start, end=end, theme=theme))
    return arcs


def strip_arc_lines(text: str) -> str:
    """去掉阶段规划行，保留其余补充说明。"""
    cleaned = _ARC_STRIP.sub("", text or "")
    return "\n".join(line for line in cleaned.splitlines() if line.strip()).strip()


def normalize_arcs_for_generation(arcs: list[ChapterArc]) -> list[ChapterArc]:
    """相邻阶段若起始章重叠，后续阶段从上一阶段末章的下一章起算，避免重复生成。"""
    if not arcs:
        return []
    sorted_arcs = sorted(arcs, key=lambda a: a.start)
    out: list[ChapterArc] = []
    for arc in sorted_arcs:
        start = arc.start
        if out and start <= out[-1].end:
            start = out[-1].end + 1
        if start > arc.end:
            continue
        out.append(ChapterArc(start=start, end=arc.end, theme=arc.theme))
    return out


def sum_normalized_arc_chapters(arcs: list[ChapterArc]) -> int:
    return sum(a.chapter_count for a in normalize_arcs_for_generation(arcs))


def expand_arcs_to_target(arcs: list[ChapterArc], target: int) -> list[ChapterArc]:
    """将分阶段规划延展/补齐至目标章数（1..target）。"""
    if not arcs or target < 1:
        return []
    normalized = normalize_arcs_for_generation(arcs)
    if not normalized:
        return []
    out: list[ChapterArc] = list(normalized)
    if out[0].start > 1:
        out.insert(
            0,
            ChapterArc(1, out[0].start - 1, f"开篇铺垫（衔接「{out[0].theme}」）"),
        )
    out = normalize_arcs_for_generation(out)
    if out[-1].end < target:
        out.append(
            ChapterArc(
                out[-1].end + 1,
                target,
                f"{out[-1].theme}（收束段）",
            )
        )
    out = normalize_arcs_for_generation(out)
    if out and out[-1].end > target:
        trimmed: list[ChapterArc] = []
        for arc in out:
            if arc.start > target:
                break
            end = min(arc.end, target)
            if arc.start <= end:
                trimmed.append(ChapterArc(arc.start, end, arc.theme))
        out = normalize_arcs_for_generation(trimmed)
    return out


def infer_chapter_count_from_arcs(arcs: list[ChapterArc]) -> int | None:
    if not arcs:
        return None
    normalized = normalize_arcs_for_generation(arcs)
    if not normalized:
        return None
    return normalized[-1].end


def build_arc_count_rule(arcs: list[ChapterArc], chapter_count: int) -> str:
    normalized = normalize_arcs_for_generation(arcs)
    lines = [
        f"【硬性要求】全书共 {chapter_count} 章，须按下列阶段分卷展开，"
        "每个 volume 对应一阶段，该卷 chapters 数量必须等于该阶段章数："
    ]
    for arc in normalized:
        n = arc.chapter_count
        lines.append(f"- 第 {arc.start}–{arc.end} 章（{n} 章），卷主题/剧情重心：{arc.theme}")
    lines.append(
        f"所有 volumes 的 chapters 之和必须恰好等于 {chapter_count}。"
        "各章 core_events 须体现所在阶段主题，阶段之间剧情衔接自然、递进清晰。"
    )
    return "\n".join(lines)


def arcs_to_metadata(arcs: list[ChapterArc]) -> list[dict]:
    return [{"start": a.start, "end": a.end, "theme": a.theme} for a in arcs]
