"""基于梗概与示例库，建立全书叙事逻辑观（生成世界观/大纲前）."""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.models import Book, ExampleFragment
from app.vector_store import get_vector_store
from webnovel_model_router import ModelRouter
from webnovel_prompts import render_template
from webnovel_shared.constants import TaskType
from webnovel_shared.genres import genre_playbook

LOGIC_VERSION = 2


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
    query = f"{book.genre} {book.logline} {book.title}"[:400]
    for hit in vector.query("example_fragments", query, book_id=str(book.id), top_k=limit):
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
        global_hits = vector.query("example_fragments", query, top_k=limit - len(out))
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

    insights = logic.get("reference_insights") or []
    if insights:
        lines.append("**参考借鉴**：")
        for ins in insights[:4]:
            if isinstance(ins, dict):
                lines.append(f"- {ins.get('pattern', '')}（{ins.get('why_fit', '')}）")

    return "\n".join(lines) if lines else json.dumps(logic, ensure_ascii=False, indent=2)


def get_stored_logic(book: Book) -> dict[str, Any] | None:
    meta = book.metadata_ or {}
    logic = meta.get("narrative_logic")
    if not isinstance(logic, dict):
        return None
    if meta.get("narrative_logic_version") != LOGIC_VERSION:
        return None
    return logic


async def study_narrative_logic(db: AsyncSession, book: Book) -> dict[str, Any]:
    settings = get_settings()
    router = ModelRouter(settings.resolved_model_config_path())
    fragments = await fetch_reference_fragments(db, book)
    prompt = render_template(
        "narrative_logic_study.j2",
        title=book.title,
        genre=book.genre,
        logline=book.logline,
        target_words=book.target_words,
        genre_playbook=genre_playbook(book.genre),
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
    return json.loads(text)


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
