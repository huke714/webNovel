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
    milestones: tuple[str, ...] = ()
    closing_hook: str = ""

    @property
    def chapter_count(self) -> int:
        return max(0, self.end - self.start + 1)


def chapter_arc_from_metadata(data: dict) -> ChapterArc | None:
    if not isinstance(data, dict):
        return None
    try:
        start, end = int(data["start"]), int(data["end"])
        theme = str(data.get("theme") or "").strip()
    except (KeyError, TypeError, ValueError):
        return None
    if start < 1 or end < start or not theme:
        return None
    raw_ms = data.get("milestones")
    milestones: tuple[str, ...] = ()
    if isinstance(raw_ms, list):
        milestones = tuple(str(m).strip() for m in raw_ms if str(m).strip())[:8]
    return ChapterArc(
        start=start,
        end=end,
        theme=theme,
        milestones=milestones,
        closing_hook=str(data.get("closing_hook") or "").strip(),
    )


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


def rebalance_arcs_to_target(arcs: list[ChapterArc], target: int) -> list[ChapterArc]:
    """将阶段边界对齐至 1..target，优先延展相邻阶段，不插入泛化 filler 主题。"""
    if not arcs or target < 1:
        return []
    normalized = normalize_arcs_for_generation(arcs)
    if not normalized:
        return []
    merged: list[ChapterArc] = []
    for arc in normalized:
        if not merged:
            start = 1 if arc.start > 1 else arc.start
            merged.append(
                ChapterArc(
                    start,
                    arc.end,
                    arc.theme,
                    milestones=arc.milestones,
                    closing_hook=arc.closing_hook,
                )
            )
            continue
        prev = merged[-1]
        if arc.start > prev.end + 1:
            merged[-1] = ChapterArc(
                prev.start,
                arc.start - 1,
                prev.theme,
                milestones=prev.milestones,
                closing_hook=prev.closing_hook,
            )
        start = max(arc.start, merged[-1].end + 1)
        if start > arc.end:
            continue
        merged.append(
            ChapterArc(
                start,
                arc.end,
                arc.theme,
                milestones=arc.milestones,
                closing_hook=arc.closing_hook,
            )
        )
    if not merged:
        return []
    last = merged[-1]
    if last.end < target:
        merged[-1] = ChapterArc(
            last.start,
            target,
            last.theme,
            milestones=last.milestones,
            closing_hook=last.closing_hook,
        )
    trimmed: list[ChapterArc] = []
    for arc in merged:
        if arc.start > target:
            break
        end = min(arc.end, target)
        if arc.start <= end:
            trimmed.append(
                ChapterArc(
                    arc.start,
                    end,
                    arc.theme,
                    milestones=arc.milestones,
                    closing_hook=arc.closing_hook,
                )
            )
    return normalize_arcs_for_generation(trimmed)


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
        lines.append(
            f"- 第 {arc.start}–{arc.end} 章（{n} 章），阶段梗概：{arc.theme}"
            "（该卷每一章的 core_events 须在此梗概定义的故事线内展开，不得偏离）"
        )
    lines.append(
        f"所有 volumes 的 chapters 之和必须恰好等于 {chapter_count}。"
        "各章 core_events 必须落实其所在阶段的梗概（谁、何地、何种冲突与转折），"
        "阶段之间仅做衔接，不得提前写入后续阶段的主线剧情。"
    )
    return "\n".join(lines)


def build_arc_stage_directive(
    arc: ChapterArc,
    batch_start: int,
    batch_end: int,
    *,
    next_arc: ChapterArc | None = None,
) -> str:
    """生成本批章节须遵循的阶段梗概说明（用于分阶段目录生成）。"""
    total = arc.chapter_count
    pos_start = batch_start - arc.start + 1
    pos_end = batch_end - arc.start + 1
    lines = [
        f"阶段范围：第 {arc.start}–{arc.end} 章（本阶段共 {total} 章）",
        f"阶段剧情梗概：{arc.theme}",
        f"本批须生成：第 {batch_start}–{batch_end} 章（本阶段内第 {pos_start}–{pos_end} 章）。",
    ]
    if arc.milestones:
        lines.append("")
        lines.append("阶段情节点（须在本阶段全部章节中按序落实，本批落在对应进度）：")
        for i, m in enumerate(arc.milestones, 1):
            lines.append(f"  {i}. {m}")
    if arc.closing_hook:
        lines.append(f"阶段末留白/钩子：{arc.closing_hook}")
    if next_arc and next_arc.theme:
        lines.append(
            f"下阶段方向（第 {next_arc.start} 章起，**禁止在本批提前写出**）：{next_arc.theme[:100]}"
        )
    lines.extend(
        [
            "",
            "硬性要求：",
            "1. 每一章的 title 与 core_events 必须服务于上述阶段梗概，按章序推进该阶段故事线；",
            "2. 不得写成与梗概无关的支线，不得跳至其他阶段或全书终局剧情；",
            "3. 若梗概含多个要素，须在本阶段全部章节中按起承转合分配，本批章节落在该阶段的对应进度；",
            "4. core_events 须写清具体场面与因果（谁、做了什么、后果），禁止空泛套话；",
            "5. 爽点密度须符合本阶段篇幅：禁止把后期高潮、终极翻盘、大结局提前到本阶段。",
        ]
    )
    if pos_start == 1:
        lines.append("6. 本批含本阶段开篇：须交代本阶段起点处境与核心矛盾。")
    if pos_end == total:
        lines.append(
            "6. 本批含本阶段收束：仅收束本阶段矛盾，可留悬念，但不得写出后续阶段才应出现的情节。"
        )
    return "\n".join(lines)


def arcs_from_plan_steps(steps: list[dict]) -> list[ChapterArc]:
    out: list[ChapterArc] = []
    for s in steps:
        arc = chapter_arc_from_metadata(s) if isinstance(s, dict) else None
        if arc:
            out.append(arc)
    return out


def sanitize_extra_feedback_for_stage(
    extra: str,
    current: ChapterArc,
    all_arcs: list[ChapterArc],
) -> str:
    """去掉作者补充中可能泄露后续阶段/全书终局的内容。"""
    text = strip_arc_lines(extra or "")
    if not text:
        return ""
    future = [a for a in all_arcs if a.start > current.end]
    kept: list[str] = []
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        drop = False
        for a in future:
            if a.theme and a.theme in stripped:
                drop = True
                break
            if re.search(
                rf"(?:第)?{a.start}\s*[~～\-—至到]\s*(?:第)?{a.end}\s*章?",
                stripped,
            ):
                drop = True
                break
        if not drop:
            kept.append(stripped)
    return "\n".join(kept).strip()


def build_stage_isolation_block(
    current: ChapterArc,
    *,
    prior_arcs: list[ChapterArc] | None = None,
    next_arc: ChapterArc | None = None,
) -> str:
    """局部上下文隔离说明：明确模型可见/不可见的规划范围。"""
    lines = [
        "【局部上下文隔离 — 必须遵守】",
        f"你正在**独立规划**第 {current.start}–{current.end} 章，本阶段唯一剧情目标：",
        f"「{current.theme}」",
        "",
        "禁止事项：",
        f"- 不得写入第 {current.end + 1} 章及之后才会发生的主线、人物命运、终极冲突或结局；",
        "- 不得因全书梗概/叙事逻辑中的后期信息而提前展开未本阶段梗概涵盖的爽点或高潮；",
        "- 本批章节的情绪曲线应服务于本阶段篇幅，避免前期章节即出现全书级高潮。",
    ]
    prior = prior_arcs or []
    if prior:
        lines.append("")
        lines.append("前序阶段（仅供衔接人物状态与因果，勿复述其全部剧情、勿提前其后内容）：")
        for a in prior:
            lines.append(
                f"- 第 {a.start}–{a.end} 章（已规划）：{a.theme[:120]}"
            )
    else:
        lines.append("")
        lines.append("（无前序已规划阶段；本阶段从全书起点按梗概开篇。）")
    if next_arc and next_arc.theme:
        lines.append("")
        lines.append(
            f"下阶段预告（仅供本阶段结尾留钩，第 {next_arc.start} 章起才展开）：{next_arc.theme[:120]}"
        )
    lines.append("")
    lines.append(
        f"允许写入范围：仅第 {current.start}–{current.end} 章，且须全部落在「{current.theme}」内。"
    )
    return "\n".join(lines)


def build_isolated_logline_blurb(book_logline: str, arc: ChapterArc, *, max_len: int = 720) -> str:
    """全书梗概的截断摘录，附加隔离声明，避免模型按全篇展开。"""
    blurb = (book_logline or "").strip()
    if len(blurb) > max_len:
        blurb = blurb[: max_len - 1].rstrip() + "…"
    if not blurb:
        blurb = "（作者未提供全书梗概）"
    return (
        f"{blurb}\n\n"
        f"⚠️ 以上为全书背景摘录，仅供人物/世界观锚定。"
        f"本任务**仅**生成第 {arc.start}–{arc.end} 章目录，剧情重心只能是：「{arc.theme}」。"
        "摘录中的终局、后期势力、后续主线**不得**出现在本批章节大纲中。"
    )


def build_isolated_narrative_logic(logic_text: str, arc: ChapterArc) -> str:
    """叙事逻辑观注入时附加阶段边界。"""
    base = (logic_text or "").strip() or "（未设定）"
    return (
        f"{base}\n\n"
        f"（应用范围：仅指导第 {arc.start}–{arc.end} 章的节奏与因果写法；"
        f"不得据此推断并提前写入超出「{arc.theme}」的情节。）"
    )


def build_stage_user_feedback(
    arc: ChapterArc,
    extra_feedback: str = "",
    *,
    include_theme_header: bool = False,
) -> str:
    """合并阶段梗概与作者补充说明，供阶段内逐批生成时注入。"""
    parts: list[str] = []
    if include_theme_header:
        parts.extend(
            [
                f"【本阶段梗概·须贯穿本阶段全部章节】{arc.theme}",
                f"（第 {arc.start}–{arc.end} 章，共 {arc.chapter_count} 章；章节目录须按此故事线依次展开）",
            ]
        )
    extra = (extra_feedback or "").strip()
    if extra:
        parts.append(f"【作者补充·限本阶段】{extra}")
    return "\n".join(parts)


def arcs_to_metadata(arcs: list[ChapterArc]) -> list[dict]:
    out: list[dict] = []
    for a in arcs:
        item: dict = {"start": a.start, "end": a.end, "theme": a.theme}
        if a.milestones:
            item["milestones"] = list(a.milestones)
        if a.closing_hook:
            item["closing_hook"] = a.closing_hook
        out.append(item)
    return out
