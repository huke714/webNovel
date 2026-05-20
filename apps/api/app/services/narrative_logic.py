"""基于梗概与示例库，建立全书叙事逻辑观（生成世界观/大纲前）."""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.services.text_escape import escape_fstring
from app.models import Book, ExampleFragment
from app.services.router_factory import get_model_router
from app.vector_store import get_vector_store
from webnovel_model_router import ModelRouter
from webnovel_prompts import PromptTemplate, render_template
from webnovel_shared.constants import TaskType
from webnovel_shared.genre_references import (
    format_reference_works_catalog,
    genre_reference_works,
)
from webnovel_shared.genres import genre_playbook

LOGIC_VERSION = 3


def _strip_title(title: str) -> str:
    t = (title or "").strip()
    for prefix in ("《", "「"):
        if t.startswith(prefix):
            t = t[1:]
    for suffix in ("》", "」"):
        if t.endswith(suffix):
            t = t[:-1]
    return t.strip()


def merge_reference_works(
    logic: dict[str, Any],
    catalog: list[dict[str, str]],
) -> list[dict[str, str]]:
    """合并 LLM 输出与类型名录，保证佳作名称可展示。"""
    by_title: dict[str, dict[str, str]] = {}
    for item in catalog:
        title = _strip_title(item.get("title", ""))
        if title:
            by_title[title] = {
                "title": title,
                "focus": item.get("focus", ""),
                "why_fit": "",
            }
    raw = logic.get("reference_works") or []
    if isinstance(raw, list):
        for entry in raw:
            if not isinstance(entry, dict):
                continue
            title = _strip_title(str(entry.get("title", "")))
            if not title:
                continue
            prev = by_title.get(title, {"title": title, "focus": "", "why_fit": ""})
            focus = str(entry.get("focus", "") or entry.get("pattern", "")).strip()
            why = str(entry.get("why_fit", "")).strip()
            if focus:
                prev["focus"] = focus
            if why:
                prev["why_fit"] = why
            by_title[title] = prev
    for ins in logic.get("reference_insights") or []:
        if not isinstance(ins, dict):
            continue
        from_raw = str(ins.get("from", "")).strip()
        title = _strip_title(from_raw.replace("示例库", "").strip())
        if not title or len(title) > 40:
            continue
        if title not in by_title:
            by_title[title] = {
                "title": title,
                "focus": str(ins.get("pattern", ""))[:120],
                "why_fit": str(ins.get("why_fit", ""))[:120],
            }
    return list(by_title.values())


async def fetch_reference_fragments(
    db: AsyncSession,
    book: Book,
    *,
    limit: int = 6,
) -> list[dict[str, Any]]:
    """从示例库与向量库检索可参考片段。"""
    out: list[dict[str, Any]] = []
    seen: set[str] = set()

    vector = get_vector_store()
    query = f"{book.genre} {escape_fstring(book.logline)} {escape_fstring(book.title)}"[:400]
    for hit in await vector.query_async("example_fragments", query, book_id=str(book.id), top_k=limit):
        text = (hit.get("text") or "").strip()
        if not text or text in seen:
            continue
        seen.add(text)
        out.append(
            {
                "content": text,
                "scene_tags": (hit.get("metadata") or {}).get("scene_tags", "").split(",")
                if isinstance((hit.get("metadata") or {}).get("scene_tags"), str)
                else [],
                "technique_annotation": "",
            }
        )

    if len(out) < limit:
        global_hits = await vector.query_async("example_fragments", query, top_k=limit - len(out))
        for hit in global_hits:
            text = (hit.get("text") or "").strip()
            if not text or text in seen:
                continue
            seen.add(text)
            out.append(
                {
                    "content": text,
                    "scene_tags": [],
                    "technique_annotation": "",
                }
            )

    if len(out) < limit:
        result = await db.execute(
            select(ExampleFragment)
            .where(
                or_(ExampleFragment.book_id == book.id, ExampleFragment.book_id.is_(None))
            )
            .order_by(ExampleFragment.created_at.desc())
            .limit(limit - len(out))
        )
        for frag in result.scalars().all():
            if frag.content in seen:
                continue
            seen.add(frag.content)
            out.append(
                {
                    "content": frag.content,
                    "scene_tags": frag.scene_tags or [],
                    "technique_annotation": frag.technique_annotation or "",
                }
            )

    return out[:limit]


def format_narrative_logic_text(logic: dict[str, Any] | None) -> str:
    if not logic:
        return "（尚未建立叙事逻辑观）"

    lines: list[str] = []
    if logic.get("genre_positioning"):
        lines.append(f"**定位**：{logic['genre_positioning']}")

    core = logic.get("core_logic") or {}
    if core.get("central_conflict"):
        lines.append(f"**核心矛盾**：{core['central_conflict']}")
    for label, key in (
        ("因果链", "premise_chain"),
        ("升级阶梯", "escalation_ladder"),
    ):
        items = core.get(key) or []
        if items:
            lines.append(f"**{label}**：" + "；".join(str(x) for x in items))
    if core.get("payoff_rhythm"):
        lines.append(f"**爽点节奏**：{core['payoff_rhythm']}")

    emotional = logic.get("emotional_core") or {}
    if emotional.get("reader_hook"):
        lines.append(f"**情感抓手**：{emotional['reader_hook']}")
    if emotional.get("theme_undercurrent"):
        lines.append(f"**情感底色**：{emotional['theme_undercurrent']}")
    touchstones = emotional.get("touchstone_moments") or []
    if touchstones:
        lines.append("**共鸣情境**：" + "；".join(str(x) for x in touchstones))

    craft = logic.get("craft_principles") or []
    if craft:
        lines.append("**写作原则**：" + "；".join(str(x) for x in craft))

    for title, key in (
        ("世界逻辑原则", "world_logic_principles"),
        ("大纲逻辑原则", "outline_logic_principles"),
        ("应规避", "pitfalls"),
    ):
        items = logic.get(key) or []
        if items:
            lines.append(f"**{title}**：" + "；".join(str(x) for x in items))

    works = logic.get("reference_works") or []
    if works:
        lines.append("**借鉴佳作（结构与情感逻辑）**：")
        for w in works[:8]:
            if isinstance(w, dict):
                title = w.get("title", "")
                focus = w.get("focus", "")
                why = w.get("why_fit", "")
                line = f"- 《{title}》"
                if focus:
                    line += f"：{focus}"
                if why:
                    line += f"（{why}）"
                lines.append(line)

    insights = logic.get("reference_insights") or []
    if insights:
        lines.append("**参考借鉴**：")
        for ins in insights[:4]:
            if isinstance(ins, dict):
                lines.append(f"- {ins.get('pattern', '')}（{ins.get('why_fit', '')}）")

    return "\n".join(lines) if lines else json.dumps(logic, ensure_ascii=False, indent=2)


def extract_reference_works(logic: dict[str, Any] | None) -> list[dict[str, str]]:
    if not logic:
        return []
    works = logic.get("reference_works")
    if not isinstance(works, list):
        return []
    out: list[dict[str, str]] = []
    for w in works:
        if isinstance(w, dict) and w.get("title"):
            out.append(
                {
                    "title": str(w["title"]),
                    "focus": str(w.get("focus", "")),
                    "why_fit": str(w.get("why_fit", "")),
                }
            )
    return out


def get_stored_logic(book: Book) -> dict[str, Any] | None:
    meta = book.metadata_ or {}
    logic = meta.get("narrative_logic")
    if not isinstance(logic, dict):
        return None
    if meta.get("narrative_logic_version") != LOGIC_VERSION:
        return None
    return logic


async def study_narrative_logic(db: AsyncSession, book: Book) -> dict[str, Any]:
    router = get_model_router()
    fragments = await fetch_reference_fragments(db, book)
    catalog = genre_reference_works(book.genre)
    prompt = render_template(
        PromptTemplate.NARRATIVE_LOGIC_STUDY,
        title=book.title,
        genre=book.genre,
        logline=book.logline,
        target_words=book.target_words,
        genre_playbook=genre_playbook(book.genre),
        reference_works_catalog=format_reference_works_catalog(book.genre),
        reference_fragments=fragments,
    )
    resp = await router.complete(
        TaskType.NARRATIVE_LOGIC_STUDY,
        [
            {
                "role": "system",
                "content": (
                    "你是网文策划专家。只输出合法 JSON。"
                    "逻辑观须强调深入人心、人物驱动，反对词藻堆砌与套路泛滥；借鉴规律而非抄袭原文。"
                ),
            },
            {"role": "user", "content": prompt},
        ],
        temperature=0.35,
        response_format={"type": "json_object"},
    )
    text = resp.content.strip()
    if text.startswith("```"):
        text = text.split("\n", 1)[-1]
        if text.endswith("```"):
            text = text.rsplit("```", 1)[0]
    logic = json.loads(text)
    logic["reference_works"] = merge_reference_works(logic, catalog)
    return logic


async def save_narrative_logic(db: AsyncSession, book: Book, logic: dict[str, Any]) -> None:
    meta = dict(book.metadata_ or {})
    meta["narrative_logic"] = logic
    meta["narrative_logic_version"] = LOGIC_VERSION
    meta["narrative_logic_studied_at"] = datetime.now(timezone.utc).isoformat()
    book.metadata_ = meta
    await db.flush()


async def ensure_narrative_logic(
    db: AsyncSession,
    book: Book,
    *,
    force: bool = False,
) -> dict[str, Any]:
    """若尚无逻辑观则学习；force 时重新学习。"""
    if not force:
        stored = get_stored_logic(book)
        if stored:
            return stored
    logic = await study_narrative_logic(db, book)
    await save_narrative_logic(db, book, logic)
    return logic


async def ensure_narrative_logic_for_book_id(
    db: AsyncSession,
    book_id: uuid.UUID,
    user_id: uuid.UUID,
    *,
    force: bool = False,
) -> dict[str, Any]:
    result = await db.execute(select(Book).where(Book.id == book_id, Book.user_id == user_id))
    book = result.scalar_one_or_none()
    if not book:
        raise ValueError("Book not found")
    return await ensure_narrative_logic(db, book, force=force)
