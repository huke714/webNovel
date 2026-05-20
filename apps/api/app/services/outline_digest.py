"""Digest helpers for outline prompts and reviews."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from app.models import Book, Chapter, Volume


def chapter_has_body(ch: "Chapter") -> bool:
    return bool((ch.content or "").strip() or (ch.summary or "").strip())


def chapter_has_prose(ch: "Chapter") -> bool:
    body = (ch.content or "").strip()
    if not body:
        return False
    return body.count("。") >= 2 or body.count("\n") >= 2 or len(body) >= 120


def format_current_outline_digest(
    chapters: list["Chapter"],
    volumes: list["Volume"],
) -> str:
    if not chapters:
        return "（尚无章节）"
    vol_by_id = {v.id: v for v in volumes}
    lines: list[str] = []
    for ch in sorted(chapters, key=lambda c: c.order_index):
        snap = ch.outline_snapshot or {}
        events = snap.get("core_events") or []
        ev_text = "；".join(str(e) for e in events[:4]) if events else "（无）"
        vol = vol_by_id.get(ch.volume_id) if ch.volume_id else None
        vol_title = (vol.title if vol else "").strip()
        status = "已有正文" if chapter_has_body(ch) else "仅大纲"
        title = (ch.title or "").strip() or f"第{ch.order_index}章"
        shuang = snap.get("shuangdian_type") or "—"
        curve = " → ".join(str(x) for x in (snap.get("emotion_curve") or [])[:5])
        lines.append(
            f"第{ch.order_index}章《{title}》[{status}]"
            + (f" 卷:{vol_title}" if vol_title else "")
            + f" 爽点:{shuang}"
            + (f" 情绪:{curve}" if curve else "")
            + f"\n  事件:{ev_text}"
        )
    return "\n".join(lines)


def format_compact_outline_digest(
    chapters: list["Chapter"],
    volumes: list["Volume"],
    *,
    max_chapters: int | None = None,
) -> str:
    """Compact digest for prompt injection to reduce token size."""
    sorted_chs = sorted(chapters, key=lambda c: c.order_index)
    if max_chapters is not None and len(sorted_chs) > max_chapters:
        sorted_chs = sorted_chs[-max_chapters:]
    lines: list[str] = []
    for ch in sorted_chs:
        snap = ch.outline_snapshot or {}
        events = snap.get("core_events") or []
        ev_parts = [str(e).strip()[:50] for e in events[:2] if str(e).strip()]
        ev_text = "；".join(ev_parts) if ev_parts else "—"
        title = (ch.title or "").strip() or f"第{ch.order_index}章"
        status = "正文" if chapter_has_body(ch) else "大纲"
        lines.append(f"{ch.order_index}.《{title}》[{status}] {ev_text}")
    return "\n".join(lines) if lines else "（无）"


def summarize_planned_chapters(
    chapters: list[dict],
    *,
    tail: int = 12,
    isolated: bool = False,
) -> str:
    if not chapters:
        return "（尚无章节）"
    effective_tail = min(tail, 10) if isolated else tail
    lines: list[str] = []
    start = max(0, len(chapters) - effective_tail)
    for order, ch in enumerate(chapters[start:], start + start + 1):
        events = ch.get("core_events") or []
        ev = "；".join(str(e) for e in events[:3]) if events else "（待展开）"
        if isolated and len(ev) > 200:
            ev = ev[:199] + "…"
        title = ch.get("title") or f"第{order}章"
        lines.append(f"第{order}章《{title}》：{ev}")
    if len(chapters) > effective_tail:
        hidden = len(chapters) - effective_tail
        prefix = (
            f"（前序共 {len(chapters)} 章，仅摘录衔接用最近 {effective_tail} 章；"
            "勿依据已删节的远期伏笔展开本批）"
            if isolated
            else f"（前 {hidden} 章已规划，以下为最近章节）"
        )
        lines.insert(0, prefix)
    if isolated:
        lines.append("（以上仅为前序衔接；本批须在当阶段范围内独立展开，不得提前后期剧情。）")
    return "\n".join(lines)


def placeholder_chapter(order: int, book: "Book") -> dict:
    logline = (book.logline or book.title or "主线")[:60]
    return {
        "title": f"第{order}章",
        "core_events": [
            f"承接前文，围绕「{logline}」推进新的冲突与抉择",
            "设置本章钩子并抛出下一章悬念",
        ],
        "shuangdian_type": "冲突升级",
        "emotion_curve": ["紧张", "爆发", "悬念"],
        "target_words": 3000,
    }
