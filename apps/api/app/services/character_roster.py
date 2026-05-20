"""人物名册：锁定主角名、关系，减少 AI 写乱."""

from __future__ import annotations

import json
import re
import uuid
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Book, Character, CharacterState, Chapter, WorldSetting
from app.services.router_factory import get_model_router
from app.services.text_escape import escape_fstring
from webnovel_model_router import ModelRouter
from webnovel_shared.constants import TaskType


def get_protagonist_name(book: Book | None, characters: list[Character]) -> str:
    meta = (book.metadata_ or {}) if book else {}
    name = (meta.get("protagonist_name") or "").strip()
    if name:
        return name
    roster = format_character_roster(characters, book)
    for r in roster:
        if r.get("is_protagonist"):
            return str(r.get("name") or "")
    return characters[0].name if characters else ""


def format_character_roster(characters: list[Character], book: Book | None = None) -> list[dict[str, Any]]:
    meta = (book.metadata_ or {}) if book else {}
    protagonist_name = meta.get("protagonist_name") or ""
    if not protagonist_name and characters:
        protagonist_name = characters[0].name

    roster: list[dict[str, Any]] = []
    for i, c in enumerate(characters):
        is_protagonist = c.name == protagonist_name or (i == 0 and not meta.get("protagonist_name"))
        relations = c.relations or []
        rel_text = ""
        if isinstance(relations, list) and relations:
            parts = []
            for r in relations:
                if isinstance(r, dict):
                    parts.append(f"{r.get('target', '?')}：{r.get('relation', r.get('type', ''))}")
                else:
                    parts.append(str(r))
            rel_text = "；".join(parts)
        roster.append(
            {
                "id": str(c.id),
                "name": c.name,
                "is_protagonist": is_protagonist,
                "appearance": c.appearance or "",
                "personality_tags": c.personality_tags or [],
                "goals": c.goals or "",
                "golden_finger": c.golden_finger or "",
                "weaknesses": c.weaknesses or "",
                "relations_text": rel_text,
            }
        )
    return roster


async def clear_story_cast(db: AsyncSession, book_id: uuid.UUID) -> None:
    """清空人物名册时先删除状态记录，避免外键约束阻止重建。"""
    character_ids = select(Character.id).where(Character.book_id == book_id)
    await db.execute(delete(CharacterState).where(CharacterState.character_id.in_(character_ids)))
    await db.execute(delete(Character).where(Character.book_id == book_id))
    await db.flush()


async def build_scene_beats(db: AsyncSession, book_id: uuid.UUID, before_order: int, limit: int = 8) -> list[str]:
    """已写章节的核心事件，用于避免场景重复。"""
    result = await db.execute(
        select(Chapter)
        .where(Chapter.book_id == book_id, Chapter.order_index < before_order)
        .order_by(Chapter.order_index.desc())
        .limit(limit)
    )
    chapters = list(reversed(result.scalars().all()))
    beats: list[str] = []
    for ch in chapters:
        outline = ch.outline_snapshot or {}
        events = outline.get("core_events") or []
        ev = "；".join(events) if events else (ch.summary or "")[:120]
        beats.append(
            f"第{ch.order_index}章《{escape_fstring(ch.title or '未命名')}》：{escape_fstring(ev)}"
        )
    return beats


async def build_recent_openings(
    db: AsyncSession, book_id: uuid.UUID, before_order: int, limit: int = 6
) -> list[str]:
    """已写章节开篇摘录，用于禁止重复同一起手式或烂俗开头。"""
    result = await db.execute(
        select(Chapter)
        .where(
            Chapter.book_id == book_id,
            Chapter.order_index < before_order,
            Chapter.content != "",
        )
        .order_by(Chapter.order_index.desc())
        .limit(limit)
    )
    excerpts: list[str] = []
    for ch in reversed(list(result.scalars().all())):
        text = (ch.content or "").strip()
        if not text:
            continue
        first_para = text.split("\n\n")[0].strip().replace("\n", " ")
        if len(first_para) > 150:
            first_para = first_para[:150] + "…"
        if first_para:
            excerpts.append(
                f"第{ch.order_index}章《{escape_fstring(ch.title or '未命名')}》开篇：{escape_fstring(first_para)}"
            )
    return excerpts


async def ensure_story_cast(db: AsyncSession, book_id: uuid.UUID) -> list[Character]:
    """若无人设表，从梗概/世界观/已写正文抽取并写入 characters 表。"""
    result = await db.execute(select(Character).where(Character.book_id == book_id))
    existing = list(result.scalars().all())
    if existing:
        return existing

    book_r = await db.execute(select(Book).where(Book.id == book_id))
    book = book_r.scalar_one_or_none()
    if not book:
        return []

    world_r = await db.execute(select(WorldSetting).where(WorldSetting.book_id == book_id))
    world = world_r.scalar_one_or_none()
    ch_r = await db.execute(
        select(Chapter)
        .where(Chapter.book_id == book_id, Chapter.content != "")
        .order_by(Chapter.order_index)
        .limit(8)
    )
    sample_text = "\n".join(
        f"【第{c.order_index}章 {escape_fstring(c.title)}】\n{escape_fstring((c.content or '')[:2500])}"
        for c in ch_r.scalars().all()
    )

    router = get_model_router()
    era = escape_fstring(world.era_background if world else "")
    prompt = f"""从以下书籍信息抽取主要人物（3-8人），输出 JSON。
书名：{escape_fstring(book.title)}
梗概：{escape_fstring(book.logline)}
世界观：{era}
已写正文片段：
{escape_fstring(sample_text[:4000])}

格式：
{{"protagonist_name":"主角全名","characters":[{{"name":"姓名","role":"protagonist|supporting|antagonist","goals":"目标","personality_tags":["标签"],"relations":[{{"target":"另一人名","relation":"父子/仇敌/师徒"}}]}}]}}
protagonist_name 必须与 characters 中 role=protagonist 的 name 一致。姓名一经确定不得另起别名。"""
    try:
        resp = await router.complete(
            TaskType.WORLD_GENERATE,
            [{"role": "user", "content": prompt}],
            temperature=0.2,
            response_format={"type": "json_object"},
        )
        data = json.loads(resp.content)
    except Exception:
        data = _fallback_cast_from_logline(book.logline)

    protagonist = (data.get("protagonist_name") or "").strip()
    meta = dict(book.metadata_ or {})
    if protagonist:
        meta["protagonist_name"] = protagonist
        book.metadata_ = meta

    created: list[Character] = []
    for item in data.get("characters") or []:
        if not isinstance(item, dict):
            continue
        name = (item.get("name") or "").strip()
        if not name or len(name) > 20:
            continue
        c = Character(
            book_id=book_id,
            name=name,
            appearance=item.get("appearance", ""),
            personality_tags=item.get("personality_tags") or [],
            goals=item.get("goals", ""),
            golden_finger=item.get("golden_finger", ""),
            weaknesses=item.get("weaknesses", ""),
            relations=item.get("relations") or [],
        )
        db.add(c)
        created.append(c)
    if created:
        await db.flush()
        return created

    name = protagonist or _guess_name_from_logline(book.logline) or "主角"
    c = Character(book_id=book_id, name=name, goals=book.logline[:200], personality_tags=["待定"])
    db.add(c)
    await db.flush()
    meta["protagonist_name"] = name
    book.metadata_ = meta
    return [c]


def _fallback_cast_from_logline(logline: str) -> dict[str, Any]:
    name = _guess_name_from_logline(logline) or "主角"
    return {
        "protagonist_name": name,
        "characters": [
            {"name": name, "role": "protagonist", "goals": logline, "personality_tags": [], "relations": []},
        ],
    }


async def build_written_chapters_digest(
    db: AsyncSession,
    book_id: uuid.UUID,
    *,
    max_chapters: int = 12,
    excerpt_len: int = 400,
) -> str:
    """已写章节摘要/片段，供大纲生成锁定人物与剧情。"""
    result = await db.execute(
        select(Chapter)
        .where(Chapter.book_id == book_id, Chapter.content != "")
        .order_by(Chapter.order_index)
        .limit(max_chapters)
    )
    lines: list[str] = []
    for ch in result.scalars().all():
        body = (ch.content or "").strip()
        if "<" in body and ">" in body:
            from app.services.book_export import html_to_plain

            body = html_to_plain(body)
        snippet = (ch.summary or body[:excerpt_len]).strip()
        if snippet:
            lines.append(
                f"- 第{ch.order_index}章《{escape_fstring(ch.title or '未命名')}》：{escape_fstring(snippet)}"
            )
    return "\n".join(lines)


def normalize_names_in_text(text: str, canonical_names: list[str], protagonist: str = "") -> str:
    """将文本中与名册相近的误写替换为规范姓名（启发式）。"""
    if not text or not canonical_names:
        return text
    out = text
    names = sorted({n.strip() for n in canonical_names if n and len(n.strip()) >= 2}, key=len, reverse=True)
    if protagonist and protagonist not in names:
        names.insert(0, protagonist)
    generic = ("男主", "女主", "主角", "少年", "青年", "男子", "女子", "他", "她")
    if protagonist:
        for g in generic:
            if g in out and protagonist not in out:
                out = out.replace(g, protagonist, 1)
    return out


def sanitize_outline_events(
    events: list[str],
    canonical_names: list[str],
    protagonist: str = "",
) -> list[str]:
    return [normalize_names_in_text(str(e), canonical_names, protagonist) for e in events if str(e).strip()]


def _guess_name_from_logline(logline: str) -> str:
    """简单启发：匹配「XXX之YYY」或常见 2-3 字人名。"""
    if not logline:
        return ""
    m = re.search(r"([\u4e00-\u9fff]{2,4})之[\u4e00-\u9fff]{1,4}", logline)
    if m:
        return m.group(1)
    m = re.search(r"([\u4e00-\u9fff]{2,3})(?:踏上|觉醒|重生|穿越|成为)", logline)
    if m:
        return m.group(1)
    return ""
