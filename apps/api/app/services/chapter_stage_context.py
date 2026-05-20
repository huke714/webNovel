"""为先正文后标题的逐章写作组装阶段、节奏与衔接上下文."""

from __future__ import annotations

import json
import re
import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Book, Chapter
from app.services.book_export import html_to_plain
from app.services.outline_arc_plan import chapter_arc_from_metadata


def _last_sentences(text: str, count: int = 3, max_len: int = 280) -> str:
    plain = re.sub(r"\s+", " ", (text or "").strip())
    if not plain:
        return "（尚无上一章正文）"
    parts = re.split(r"(?<=[。！？!?…])", plain)
    parts = [p.strip() for p in parts if p.strip()]
    tail = "".join(parts[-count:]) if parts else plain[-max_len:]
    if len(tail) > max_len:
        tail = tail[-max_len:]
    return tail or plain[:max_len]


def _format_protagonist_state(char_states: list[dict], protagonist_name: str) -> str:
    for item in char_states:
        if item.get("name") == protagonist_name or not protagonist_name:
            state = item.get("state_json") or {}
            if isinstance(state, dict) and state:
                return json.dumps(state, ensure_ascii=False)[:500]
            break
    if char_states:
        state = (char_states[0].get("state_json") or {}) if isinstance(char_states[0], dict) else {}
        if isinstance(state, dict) and state:
            return json.dumps(state, ensure_ascii=False)[:500]
    return "（未记录；请根据上一章与大纲合理延续）"


def _title_style_hint(genre: str, override: str = "") -> str:
    if override.strip():
        return override.strip()
    g = (genre or "").strip()
    if any(k in g for k in ("宅斗", "宫斗", "古言", "女频", "复仇")):
        return "番茄女频钩子式（冲突/反转/对峙感，2–8 字，勿剧透后文）"
    if "言情" in g or "都市" in g:
        return "情绪冲突短语或对峙钩子（2–8 字）"
    if "玄幻" in g or "仙侠" in g:
        return "传统章回体（四字或六字）或意象式（名词+名词）"
    if "悬疑" in g or "推理" in g:
        return "意象式或悬念短语（勿剧透）"
    return "番茄爆款钩子式或意象短语，2–10 字"


def _rhythm_duties(order_index: int) -> list[str]:
    """按章序注入高节奏爽文的周期义务."""
    duties = ["本章必须明确推进主线或阶段目标，禁止原地踏步、禁止水章"]
    if order_index >= 2 and order_index % 2 == 0:
        duties.append("已满约 2 章周期：本章须出现矛盾升级（对立加深、赌注升高或新阻力登场）")
    if order_index >= 3 and order_index % 3 == 0:
        duties.append("已满约 3 章周期：本章须出现爽点或主角反杀/翻盘/当众打脸")
    if order_index >= 5 and order_index % 5 == 0:
        duties.append("已满约 5 章周期：本章须写出阶段小高潮（地位逆转、真相揭露或关系破裂）")
    return duties


def resolve_stage_for_order(
    book: Book,
    order_index: int,
    *,
    written_orders_in_stage: int | None = None,
) -> dict[str, Any]:
    meta = book.metadata_ or {}
    plan = meta.get("outline_plan") if isinstance(meta.get("outline_plan"), dict) else {}
    arcs_raw = plan.get("arcs") if isinstance(plan.get("arcs"), list) else meta.get("chapter_arcs")
    arcs: list[dict] = [m for m in (arcs_raw or []) if isinstance(m, dict)]

    for raw in arcs:
        arc = chapter_arc_from_metadata(raw)
        if not arc or not (arc.start <= order_index <= arc.end):
            continue
        pos = order_index - arc.start + 1
        total = arc.end - arc.start + 1
        milestones = list(arc.milestones) if arc.milestones else []
        return {
            "stage_name": f"第 {arc.start}–{arc.end} 章",
            "stage_goal": arc.theme,
            "stage_milestones": milestones,
            "stage_position": f"第 {pos} 章 / 本阶段共 {total} 章",
            "stage_closing_hook": arc.closing_hook or "",
        }

    return {
        "stage_name": "全书",
        "stage_goal": (book.logline or "")[:200] or "按梗概推进主线",
        "stage_milestones": [],
        "stage_position": f"第 {order_index} 章",
        "stage_closing_hook": "",
    }


async def build_slow_chapter_context(
    db: AsyncSession,
    chapter: Chapter,
    book: Book,
    critical: dict[str, Any],
    outline: dict[str, Any],
    *,
    slow_brake: bool = False,
    temp_guidance: str = "",
    title_style: str = "",
) -> dict[str, Any]:
    order = chapter.order_index
    prev_r = await db.execute(
        select(Chapter)
        .where(
            Chapter.book_id == chapter.book_id,
            Chapter.order_index == order - 1,
        )
        .limit(1)
    )
    prev = prev_r.scalar_one_or_none()
    prev_plain = html_to_plain(prev.content or "") if prev else ""

    stage = resolve_stage_for_order(book, order)
    protagonist = str(critical.get("protagonist_name") or "")
    char_states = critical.get("character_states") or []

    core_events = outline.get("core_events") or []
    clues = "；".join(str(e) for e in core_events[:4]) if core_events else "（可参考大纲情节点，本章勿贪多）"

    flavor = []
    if temp_guidance:
        flavor.append("作者指引优先落实")

    return {
        "genre": book.genre or "玄幻",
        "style_tone": (
            "高节奏宅斗复仇爽文：剧情/爽点/冲突密度优先；"
            "番茄女频爆款风，强钩子强反转，禁止慢热与文艺空描写"
        ),
        "rhythm_duties": _rhythm_duties(order),
        "stage_name": stage["stage_name"],
        "stage_goal": stage["stage_goal"],
        "stage_position": stage["stage_position"],
        "stage_milestones": stage["stage_milestones"],
        "stage_closing_hook": stage["stage_closing_hook"],
        "prev_ending": _last_sentences(prev_plain),
        "protagonist_state": _format_protagonist_state(char_states, protagonist),
        "location_time_hint": "（根据上一章结尾自然延续，勿突兀跳转）",
        "current_clues": clues,
        "slow_brake": slow_brake,
        "protagonist_name": protagonist,
        "character_roster": critical.get("character_roster") or [],
        "temp_guidance": (temp_guidance or "").strip(),
        "title_style_hint": _title_style_hint(book.genre or "", title_style),
    }
