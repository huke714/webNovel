"""AI 大纲展开."""

from __future__ import annotations

import json
import logging
import re
import uuid

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.models import Book, Chapter, Character, Foreshadowing, Volume, WorldSetting
from app.services.character_roster import (
    build_written_chapters_digest,
    ensure_story_cast,
    format_character_roster,
    get_protagonist_name,
    sanitize_outline_events,
)
from app.services.narrative_logic import ensure_narrative_logic, format_narrative_logic_text
from app.services.outline_arc_plan import (
    ChapterArc,
    arcs_to_metadata,
    build_arc_count_rule,
    build_arc_stage_directive,
    build_isolated_logline_blurb,
    build_isolated_narrative_logic,
    build_stage_isolation_block,
    build_stage_user_feedback,
    sanitize_extra_feedback_for_stage,
    expand_arcs_to_target,
    infer_chapter_count_from_arcs,
    normalize_arcs_for_generation,
    parse_chapter_arcs,
    strip_arc_lines,
    sum_normalized_arc_chapters,
)
from webnovel_model_router import ModelRouter
from webnovel_prompts import render_template
from webnovel_shared.constants import TaskType

logger = logging.getLogger(__name__)

MIN_CHAPTER_COUNT = 5
MAX_CHAPTER_COUNT = 300
SUPPLEMENT_BATCH_SIZE = 30
MAX_SUPPLEMENT_ROUNDS = 30
ARC_BATCH_MAX_ROUNDS = 80
ARC_WHOLE_MAX = 45
TAIL_REVISE_BATCH_SIZE = 10
OUTLINE_LLM_MAX_TOKENS = 16384

_OUTLINE_SYSTEM = (
    "你是网文策划编辑。只输出合法 JSON。"
    "大纲中人物姓名必须严格来自用户名册，禁止自造或改名。"
    "若用户指定章节总数，chapters 数量必须严格等于该数字。"
    "须包含 foreshadowings 数组（可为空），与全书大纲一致。"
    "字符串内禁止未转义双引号与换行；core_events 每条不超过 50 字；务必输出完整闭合的 JSON。"
)

_OUTLINE_ARC_STAGE_SYSTEM = (
    _OUTLINE_SYSTEM
    + " 当前为分阶段局部生成：仅允许规划指定章节区间内的目录，"
    "必须严格落在本阶段梗概内，禁止提前写入后续阶段或全书终局剧情，"
    "禁止爽点前置与叙事密度失衡（前期章节不得出现全书级高潮）。"
)


def _strip_json_fence(text: str) -> str:
    raw = (text or "").strip()
    if raw.startswith("```"):
        raw = re.sub(r"^```\w*\n?", "", raw)
        raw = re.sub(r"\n?```\s*$", "", raw)
    return raw.strip()


def _fix_trailing_commas(raw: str) -> str:
    return re.sub(r",\s*([}\]])", r"\1", raw)


def _try_raw_decode_object(raw: str) -> dict | None:
    start = raw.find("{")
    if start < 0:
        return None
    try:
        obj, _end = json.JSONDecoder().raw_decode(raw[start:])
    except json.JSONDecodeError:
        return None
    return obj if isinstance(obj, dict) else None


def _salvage_chapters_json(raw: str) -> dict | None:
    """从可能被截断的响应中提取已完整的 chapters 对象。"""
    key = '"chapters"'
    pos = raw.find(key)
    if pos < 0:
        return None
    start = raw.find("[", pos)
    if start < 0:
        return None
    chapters: list[dict] = []
    i = start + 1
    n = len(raw)
    while i < n:
        while i < n and raw[i] in " \t\n\r,":
            i += 1
        if i >= n or raw[i] == "]":
            break
        if raw[i] != "{":
            i += 1
            continue
        depth = 0
        j = i
        in_str = False
        esc = False
        while j < n:
            c = raw[j]
            if in_str:
                if esc:
                    esc = False
                elif c == "\\":
                    esc = True
                elif c == '"':
                    in_str = False
            else:
                if c == '"':
                    in_str = True
                elif c == "{":
                    depth += 1
                elif c == "}":
                    depth -= 1
                    if depth == 0:
                        j += 1
                        break
            j += 1
        chunk = raw[i:j]
        try:
            obj = json.loads(chunk)
            if isinstance(obj, dict):
                chapters.append(obj)
        except json.JSONDecodeError:
            break
        i = j
    if not chapters:
        return None
    return {"chapters": chapters}


def _parse_outline_json(text: str, *, expected_chapters: int | None = None) -> dict:
    raw = _strip_json_fence(text)
    last_err = "empty response"
    for candidate in (raw, _fix_trailing_commas(raw)):
        try:
            data = json.loads(candidate)
            if isinstance(data, dict):
                return data
        except json.JSONDecodeError as e:
            last_err = str(e)
    parsed = _try_raw_decode_object(raw)
    if parsed:
        return parsed
    salvaged = _salvage_chapters_json(raw)
    if salvaged:
        got = len(_flatten_chapters(salvaged))
        if expected_chapters is None or got == expected_chapters:
            return salvaged
        last_err = f"仅解析出 {got} 章，需要 {expected_chapters} 章"
    raise ValueError(
        "模型返回的大纲 JSON 无法解析（可能被截断或含未转义字符）。"
        "请减少单次修订的章节范围，或简化修改意见后重试。"
        f"（{last_err}）"
    )


def _flatten_chapters(data: dict) -> list[dict]:
    if isinstance(data.get("chapters"), list):
        return [c for c in data["chapters"] if isinstance(c, dict)]
    out: list[dict] = []
    for vol in data.get("volumes", []):
        if not isinstance(vol, dict):
            continue
        for ch in vol.get("chapters", []):
            if isinstance(ch, dict):
                out.append(ch)
    return out


def _format_current_outline_digest(
    chapters: list[Chapter],
    volumes: list[Volume],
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
        has_body = bool((ch.content or "").strip() or (ch.summary or "").strip())
        status = "已有正文" if has_body else "仅大纲"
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


def _format_compact_outline_digest(
    chapters: list[Chapter],
    volumes: list[Volume],
    *,
    max_chapters: int | None = None,
) -> str:
    """缩短注入 prompt 的大纲摘要，降低超长 JSON 截断概率。"""
    sorted_chs = sorted(chapters, key=lambda c: c.order_index)
    if max_chapters is not None and len(sorted_chs) > max_chapters:
        sorted_chs = sorted_chs[-max_chapters:]
    vol_by_id = {v.id: v for v in volumes}
    lines: list[str] = []
    for ch in sorted_chs:
        snap = ch.outline_snapshot or {}
        events = snap.get("core_events") or []
        ev_parts = [str(e).strip()[:50] for e in events[:2] if str(e).strip()]
        ev_text = "；".join(ev_parts) if ev_parts else "—"
        title = (ch.title or "").strip() or f"第{ch.order_index}章"
        has_body = _chapter_has_body(ch)
        status = "正文" if has_body else "大纲"
        lines.append(f"{ch.order_index}.《{title}》[{status}] {ev_text}")
    return "\n".join(lines) if lines else "（无）"


def _summarize_planned_chapters(
    chapters: list[dict],
    *,
    tail: int = 12,
    isolated: bool = False,
) -> str:
    if not chapters:
        return "（尚无章节）"
    effective_tail = min(tail, 6) if isolated else tail
    lines: list[str] = []
    start = max(0, len(chapters) - effective_tail)
    for order, ch in enumerate(chapters[start:], start + start + 1):
        events = ch.get("core_events") or []
        if isolated:
            ev = "；".join(str(e) for e in events[:2]) if events else "（待展开）"
            if len(ev) > 120:
                ev = ev[:119] + "…"
        else:
            ev = "；".join(str(e) for e in events[:3]) if events else "（待展开）"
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


def _placeholder_chapter(order: int, book: Book) -> dict:
    logline = (book.logline or book.title or "主线")[:60]
    return {
        "title": f"第{order}章",
        "core_events": [
            f"承接前文，围绕「{logline}」推进新的冲突与抉择",
            "人物关系或局势出现可感知变化",
        ],
        "shuangdian_type": "局势推进",
        "emotion_curve": ["铺垫", "紧张", "释放"],
        "target_words": 3000,
    }


def _arc_for_chapter_index(arcs: list[ChapterArc], index: int) -> ChapterArc | None:
    for arc in arcs:
        if arc.start <= index <= arc.end:
            return arc
    return None


def _split_into_volumes(
    chapter_defs: list[dict],
    arcs: list[ChapterArc] | None = None,
) -> list[tuple[str, list[dict]]]:
    n = len(chapter_defs)
    if n == 0:
        return []
    if arcs:
        normalized = normalize_arcs_for_generation(arcs)
        result: list[tuple[str, list[dict]]] = []
        for arc in normalized:
            start_i = max(0, arc.start - 1)
            end_i = min(n, arc.end)
            chunk = chapter_defs[start_i:end_i]
            if not chunk:
                continue
            title = arc.theme[:80] if arc.theme else f"第{arc.start}–{arc.end}章"
            result.append((title, chunk))
        if result:
            return result
    num_vols = min(5, max(1, (n + 9) // 10))
    per = n // num_vols
    rem = n % num_vols
    result: list[tuple[str, list[dict]]] = []
    idx = 0
    for vi in range(num_vols):
        take = per + (1 if vi < rem else 0)
        chunk = chapter_defs[idx : idx + take]
        idx += take
        if chunk:
            result.append((f"第{vi + 1}卷", chunk))
    return result


async def _call_outline_llm(
    router: ModelRouter,
    prompt: str,
    *,
    temperature: float = 0.45,
    expected_chapters: int | None = None,
    system_content: str | None = None,
) -> dict:
    system = system_content or _OUTLINE_SYSTEM
    last_error: Exception | None = None
    for attempt, temp in enumerate([temperature, max(0.2, temperature - 0.2)]):
        try:
            resp = await router.complete(
                TaskType.OUTLINE_EXPAND,
                [
                    {"role": "system", "content": system},
                    {"role": "user", "content": prompt},
                ],
                temperature=temp,
                max_tokens=OUTLINE_LLM_MAX_TOKENS,
                response_format={"type": "json_object"},
            )
            return _parse_outline_json(resp.content, expected_chapters=expected_chapters)
        except ValueError as e:
            last_error = e
            logger.warning("outline json parse failed attempt=%s: %s", attempt, e)
        except Exception as e:
            last_error = e
            logger.warning("outline llm failed attempt=%s: %s", attempt, e)
    if last_error:
        raise last_error
    raise RuntimeError("大纲生成调用失败")


async def _generate_supplemental_chapters(
    router: ModelRouter,
    book: Book,
    *,
    existing: list[dict],
    start_index: int,
    count: int,
    protagonist: str,
    logic_text: str,
    arc: ChapterArc | None = None,
    user_feedback: str = "",
    isolate_stage_context: bool = False,
    stage_isolation_block: str = "",
) -> list[dict]:
    end_index = start_index + count - 1
    arc_stage_directive = (
        build_arc_stage_directive(arc, start_index, end_index) if arc else ""
    )
    isolated = isolate_stage_context and arc is not None
    logline = (
        build_isolated_logline_blurb(book.logline or "", arc)
        if isolated
        else (book.logline or "")
    )
    narrative = (
        build_isolated_narrative_logic(logic_text, arc) if isolated else logic_text
    )
    prompt = render_template(
        "outline_generate_supplement.j2",
        title=book.title,
        genre=book.genre,
        logline=logline,
        stage_isolated=isolated,
        stage_isolation_block=stage_isolation_block if isolated else "",
        existing_summary=_summarize_planned_chapters(existing, isolated=isolated),
        start_index=start_index,
        end_index=end_index,
        chapter_count=count,
        protagonist_name=protagonist,
        narrative_logic_text=narrative,
        arc_stage_directive=arc_stage_directive,
        arc_theme=arc.theme if arc else "",
        arc_start=arc.start if arc else start_index,
        arc_end=arc.end if arc else end_index,
        user_feedback=(user_feedback or "").strip(),
    )
    system = (
        _OUTLINE_ARC_STAGE_SYSTEM
        if isolated or arc_stage_directive
        else _OUTLINE_SYSTEM
    )
    last_err: Exception | None = None
    for temp in (0.4, 0.25):
        try:
            data = await _call_outline_llm(
                router,
                prompt,
                temperature=temp,
                expected_chapters=count,
                system_content=system,
            )
            new_chapters = _flatten_chapters(data)
            if len(new_chapters) >= count:
                return new_chapters[:count]
            last_err = ValueError(f"仅返回 {len(new_chapters)} 章，需要 {count} 章")
        except Exception as e:
            last_err = e
            logger.warning("supplemental outline failed temp=%s: %s", temp, e)
    if last_err:
        logger.warning("supplemental outline exhausted: %s", last_err)
    return []


async def _ensure_chapter_defs_count(
    router: ModelRouter,
    book: Book,
    chapter_defs: list[dict],
    target: int,
    *,
    protagonist: str,
    logic_text: str,
    arcs: list[ChapterArc] | None = None,
    user_feedback: str = "",
) -> list[dict]:
    if len(chapter_defs) > target:
        return chapter_defs[:target]

    normalized_arcs = normalize_arcs_for_generation(arcs) if arcs else []
    max_rounds = max(
        MAX_SUPPLEMENT_ROUNDS,
        (target - len(chapter_defs) + SUPPLEMENT_BATCH_SIZE - 1) // SUPPLEMENT_BATCH_SIZE + 2,
    )

    rounds = 0
    while len(chapter_defs) < target and rounds < max_rounds:
        missing = target - len(chapter_defs)
        batch = min(missing, SUPPLEMENT_BATCH_SIZE)
        start_index = len(chapter_defs) + 1
        arc = _arc_for_chapter_index(normalized_arcs, start_index)
        extra = await _generate_supplemental_chapters(
            router,
            book,
            existing=chapter_defs,
            start_index=start_index,
            count=batch,
            protagonist=protagonist,
            logic_text=logic_text,
            arc=arc,
            user_feedback=user_feedback,
        )
        if not extra:
            rounds += 1
            continue
        chapter_defs.extend(extra)
        rounds += 1

    if len(chapter_defs) < target:
        raise ValueError(
            f"续写大纲未完成：已生成 {len(chapter_defs)} 章，目标 {target} 章。"
            "请简化分阶段规划、减少章节数或稍后重试。"
        )
    return chapter_defs[:target]


def _normalize_foreshadowing_entries(data: dict) -> list[dict]:
    raw = data.get("foreshadowings")
    if not isinstance(raw, list):
        return []
    out: list[dict] = []
    for item in raw:
        if not isinstance(item, dict):
            continue
        desc = (item.get("description") or item.get("desc") or "").strip()
        if not desc:
            continue
        importance = str(item.get("importance") or "medium").lower()
        if importance not in ("high", "medium", "low"):
            importance = "medium"
        plant_idx = item.get("plant_chapter_index") or item.get("chapter_index")
        try:
            plant_idx = int(plant_idx) if plant_idx is not None else None
        except (TypeError, ValueError):
            plant_idx = None
        if plant_idx is not None and plant_idx < 1:
            plant_idx = None
        out.append(
            {
                "description": desc[:2000],
                "importance": importance,
                "plant_chapter_index": plant_idx,
            }
        )
    return out


async def _persist_outline_foreshadowings(
    db: AsyncSession,
    book_id: uuid.UUID,
    foreshadowing_defs: list[dict],
) -> int:
    if not foreshadowing_defs:
        return 0
    result = await db.execute(
        select(Chapter.id, Chapter.order_index)
        .where(Chapter.book_id == book_id)
        .order_by(Chapter.order_index)
    )
    by_order = {row.order_index: row.id for row in result.all()}
    max_order = max(by_order.keys()) if by_order else 0
    created = 0
    for fd in foreshadowing_defs:
        plant_id = None
        idx = fd.get("plant_chapter_index")
        if idx is not None and max_order and 1 <= idx <= max_order:
            plant_id = by_order.get(idx)
        db.add(
            Foreshadowing(
                book_id=book_id,
                description=fd["description"],
                importance=fd["importance"],
                status="open",
                planted_chapter_id=plant_id,
            )
        )
        created += 1
    await db.flush()
    return created


async def _persist_chapter_defs(
    db: AsyncSession,
    book_id: uuid.UUID,
    chapter_defs: list[dict],
    names: list[str],
    protagonist: str,
    *,
    arcs: list[ChapterArc] | None = None,
) -> int:
    order = 0
    for vi, (vol_title, vol_chapters) in enumerate(_split_into_volumes(chapter_defs, arcs)):
        v = Volume(book_id=book_id, title=vol_title, order_index=vi)
        db.add(v)
        await db.flush()
        for ch_data in vol_chapters:
            order += 1
            clean = _sanitize_chapter_outline(ch_data, names, protagonist)
            ch = Chapter(
                book_id=book_id,
                volume_id=v.id,
                order_index=order,
                title=clean["title"] or f"第{order}章",
                outline_snapshot={
                    "core_events": clean["core_events"],
                    "shuangdian_type": clean["shuangdian_type"],
                    "emotion_curve": clean["emotion_curve"],
                    "target_words": clean["target_words"],
                },
            )
            db.add(ch)
    await db.flush()
    return order


def _chapter_has_body(ch: Chapter) -> bool:
    return bool((ch.content or "").strip() or (ch.summary or "").strip())


def _chapter_has_prose(ch: Chapter) -> bool:
    """用户实际写的正文（不含仅 AI 摘要）。"""
    return bool((ch.content or "").strip())


def resolve_revise_from_order(
    chapters: list[Chapter],
    *,
    from_order_index: int | None = None,
    auto_from_after_written: bool = False,
) -> int:
    """返回从第几章开始修订（含该章）。"""
    if not chapters:
        raise ValueError("暂无章节")
    max_order = max(c.order_index for c in chapters)
    if auto_from_after_written:
        written = [c.order_index for c in chapters if _chapter_has_prose(c)]
        if not written:
            raise ValueError(
                "尚无章节正文，无法自动确定后续修订起点。"
                "请先在写作页撰写部分章节，或手动指定「从第 N 章起」。"
            )
        start = max(written) + 1
        if start > max_order:
            raise ValueError(
                "按正文判断，全书已无后续章节可修订。"
                "请手动指定「从第 N 章起」或使用全书修正。"
            )
        return start
    if from_order_index is not None:
        if from_order_index < 1 or from_order_index > max_order:
            raise ValueError(f"起始章节须在 1–{max_order} 之间")
        return from_order_index
    return 1


async def _apply_outline_revision_in_place(
    db: AsyncSession,
    book_id: uuid.UUID,
    chapters: list[Chapter],
    data: dict,
    names: list[str],
    protagonist: str,
    *,
    from_order_index: int = 1,
    through_order_index: int | None = None,
) -> int:
    """就地更新大纲；from_order_index>1 时仅更新该章及之后（可指定 through 为单批上限）。返回实际修订章数。"""
    sorted_chs = sorted(chapters, key=lambda c: c.order_index)
    if through_order_index is not None:
        tail_chs = [
            c
            for c in sorted_chs
            if from_order_index <= c.order_index <= through_order_index
        ]
    else:
        tail_chs = [c for c in sorted_chs if c.order_index >= from_order_index]
    if not tail_chs:
        raise ValueError("没有可修订的后续章节")

    raw_chapters = data.get("chapters")
    if isinstance(raw_chapters, list) and raw_chapters:
        new_defs = [c for c in raw_chapters if isinstance(c, dict)]
    else:
        new_defs = _flatten_chapters(data)

    if len(new_defs) != len(tail_chs):
        if through_order_index is not None and through_order_index > from_order_index:
            range_hint = f"第 {from_order_index}–{through_order_index} 章"
        else:
            range_hint = f"第 {from_order_index} 章起"
        raise ValueError(
            f"修订后章节数为 {len(new_defs)}，应为 {len(tail_chs)} 章（{range_hint}）。"
            "请调整意见后重试。"
        )
    for ch, ch_data in zip(tail_chs, new_defs):
        clean = _sanitize_chapter_outline(ch_data, names, protagonist)
        ch.title = clean["title"] or f"第{ch.order_index}章"
        ch.outline_snapshot = {
            "core_events": clean["core_events"],
            "shuangdian_type": clean["shuangdian_type"],
            "emotion_curve": clean["emotion_curve"],
            "target_words": clean["target_words"],
        }
    if from_order_index <= 1:
        vol_payload = data.get("volumes")
        if isinstance(vol_payload, list) and vol_payload:
            vol_r = await db.execute(
                select(Volume).where(Volume.book_id == book_id).order_by(Volume.order_index)
            )
            existing_vols = list(vol_r.scalars().all())
            for i, vd in enumerate(vol_payload):
                if not isinstance(vd, dict) or i >= len(existing_vols):
                    break
                title = str(vd.get("title") or "").strip()
                if title:
                    existing_vols[i].title = title
    await db.flush()
    return len(tail_chs)


async def _merge_tail_foreshadowings(
    db: AsyncSession,
    book_id: uuid.UUID,
    data: dict,
    from_order_index: int,
) -> int:
    """保留前序章节相关伏笔，替换后续/open 伏笔。"""
    ch_r = await db.execute(
        select(Chapter.id, Chapter.order_index).where(Chapter.book_id == book_id)
    )
    by_id = {row.id: row.order_index for row in ch_r.all()}
    fs_r = await db.execute(select(Foreshadowing).where(Foreshadowing.book_id == book_id))
    existing = list(fs_r.scalars().all())
    keep_ids: list[uuid.UUID] = []
    for fs in existing:
        if fs.status == "resolved":
            keep_ids.append(fs.id)
            continue
        planted = fs.planted_chapter_id
        if planted and by_id.get(planted, 0) < from_order_index:
            keep_ids.append(fs.id)
    delete_ids = [fs.id for fs in existing if fs.id not in keep_ids]
    if delete_ids:
        await db.execute(delete(Foreshadowing).where(Foreshadowing.id.in_(delete_ids)))
        await db.flush()
    defs = _normalize_foreshadowing_entries(data)
    tail_defs = []
    for fd in defs:
        idx = fd.get("plant_chapter_index")
        if idx is not None and idx < from_order_index:
            continue
        tail_defs.append(fd)
    if not tail_defs:
        return 0
    return await _persist_outline_foreshadowings(db, book_id, tail_defs)


async def _replace_book_foreshadowings(
    db: AsyncSession,
    book_id: uuid.UUID,
    data: dict,
) -> int:
    defs = _normalize_foreshadowing_entries(data)
    if not defs:
        return 0
    await db.execute(delete(Foreshadowing).where(Foreshadowing.book_id == book_id))
    await db.flush()
    return await _persist_outline_foreshadowings(db, book_id, defs)


def _build_outline_prompt(
    book: Book,
    world: WorldSetting | None,
    roster: list[dict],
    protagonist_name: str,
    chapter_count: int | None,
    narrative_logic_text: str,
    written_digest: str,
    user_feedback: str = "",
    *,
    arcs: list[ChapterArc] | None = None,
) -> str:
    if chapter_count is not None and arcs:
        count_rule = build_arc_count_rule(arcs, chapter_count)
    elif chapter_count is not None:
        count_rule = (
            f"【硬性要求】全书章节总数必须恰好为 {chapter_count} 章，分 2–5 卷，各卷章节数大致均衡。"
            f"JSON 中所有卷的 chapters 数组长度之和必须等于 {chapter_count}，不得多也不得少。"
            f"生成前请自检：统计 chapters 总数，确认等于 {chapter_count}。"
        )
    else:
        count_rule = (
            "请根据梗概体量合理安排章节总数，建议 15–40 章；分 2–4 卷，各卷章节数大致均衡。"
        )

    return render_template(
        "outline_generate.j2",
        title=book.title,
        genre=book.genre,
        logline=book.logline,
        world_setting=world.era_background if world else "（未设定）",
        protagonist_name=protagonist_name,
        character_roster=roster,
        written_digest=written_digest,
        narrative_logic_text=narrative_logic_text,
        count_rule=count_rule,
        user_feedback=(user_feedback or "").strip(),
    )


def _sanitize_chapter_outline(
    ch_data: dict,
    canonical_names: list[str],
    protagonist: str,
) -> dict:
    events = sanitize_outline_events(
        list(ch_data.get("core_events") or []),
        canonical_names,
        protagonist,
    )
    return {
        "title": ch_data.get("title", ""),
        "core_events": events,
        "shuangdian_type": ch_data.get("shuangdian_type", ""),
        "emotion_curve": ch_data.get("emotion_curve", []),
        "target_words": ch_data.get("target_words", 3000),
    }


def _build_tail_revise_prompt(
    book: Book,
    *,
    world: WorldSetting | None,
    roster: list[dict],
    protagonist: str,
    written_digest: str,
    logic_text: str,
    user_feedback: str,
    from_order: int,
    through_order: int,
    locked_chapters: list[Chapter],
    tail_batch: list[Chapter],
    volumes: list[Volume],
    refresh_foreshadowings: bool,
) -> str:
    batch_from = tail_batch[0].order_index
    batch_through = tail_batch[-1].order_index
    return render_template(
        "outline_revise_tail.j2",
        title=book.title,
        genre=book.genre,
        logline=book.logline,
        world_setting=world.era_background if world else "（未设定）",
        protagonist_name=protagonist,
        character_roster=roster,
        written_digest=written_digest[:4000] if written_digest else "",
        narrative_logic_text=logic_text,
        user_feedback=user_feedback,
        from_order=batch_from,
        through_order=batch_through,
        locked_count=len(locked_chapters),
        locked_through=from_order - 1 if from_order > 1 else 0,
        tail_count=len(tail_batch),
        locked_outline_digest=_format_compact_outline_digest(locked_chapters, volumes, max_chapters=20),
        tail_outline_digest=_format_compact_outline_digest(tail_batch, volumes),
        refresh_foreshadowings=refresh_foreshadowings,
    )


async def _revise_outline_tail_batched(
    db: AsyncSession,
    router: ModelRouter,
    book: Book,
    book_id: uuid.UUID,
    chapters: list[Chapter],
    volumes: list[Volume],
    *,
    locked: list[Chapter],
    tail: list[Chapter],
    from_order: int,
    names: list[str],
    protagonist: str,
    world: WorldSetting | None,
    roster: list[dict],
    written_digest: str,
    logic_text: str,
    user_feedback: str,
    refresh_foreshadowings: bool,
) -> int:
    """后续章节过多时分批调用 LLM，避免 JSON 被截断。"""
    total_revised = 0
    batches = [
        tail[i : i + TAIL_REVISE_BATCH_SIZE] for i in range(0, len(tail), TAIL_REVISE_BATCH_SIZE)
    ]
    for bi, batch in enumerate(batches):
        is_last = bi == len(batches) - 1
        context_locked = locked + tail[: bi * TAIL_REVISE_BATCH_SIZE]
        prompt = _build_tail_revise_prompt(
            book,
            world=world,
            roster=roster,
            protagonist=protagonist,
            written_digest=written_digest,
            logic_text=logic_text,
            user_feedback=user_feedback,
            from_order=from_order,
            through_order=max(c.order_index for c in chapters),
            locked_chapters=context_locked,
            tail_batch=batch,
            volumes=volumes,
            refresh_foreshadowings=refresh_foreshadowings and is_last,
        )
        data = await _call_outline_llm(
            router,
            prompt,
            temperature=0.35,
            expected_chapters=len(batch),
        )
        total_revised += await _apply_outline_revision_in_place(
            db,
            book_id,
            chapters,
            data,
            names,
            protagonist,
            from_order_index=batch[0].order_index,
            through_order_index=batch[-1].order_index,
        )
        if refresh_foreshadowings and is_last:
            await _merge_tail_foreshadowings(db, book_id, data, from_order)
    return total_revised


async def revise_outline_for_book(
    db: AsyncSession,
    book_id: uuid.UUID,
    user_id: uuid.UUID,
    user_feedback: str,
    *,
    refresh_foreshadowings: bool = True,
    from_order_index: int | None = None,
    auto_from_after_written: bool = False,
) -> tuple[int, int, int, int]:
    """修订大纲。返回 (全书章数, 本次修订章数, 伏笔更新数, 起始章序号)。"""
    feedback = (user_feedback or "").strip()
    if not feedback:
        raise ValueError("请填写大纲修改意见")

    book_r = await db.execute(select(Book).where(Book.id == book_id, Book.user_id == user_id))
    book = book_r.scalar_one_or_none()
    if not book:
        raise ValueError("Book not found")

    ch_r = await db.execute(
        select(Chapter).where(Chapter.book_id == book_id).order_by(Chapter.order_index)
    )
    chapters = list(ch_r.scalars().all())
    if not chapters:
        raise ValueError("暂无章节大纲，请先生成全书大纲")

    vol_r = await db.execute(
        select(Volume).where(Volume.book_id == book_id).order_by(Volume.order_index)
    )
    volumes = list(vol_r.scalars().all())

    await ensure_story_cast(db, book_id)
    world_r = await db.execute(select(WorldSetting).where(WorldSetting.book_id == book_id))
    world = world_r.scalar_one_or_none()
    char_r = await db.execute(select(Character).where(Character.book_id == book_id))
    chars = list(char_r.scalars().all())
    roster = format_character_roster(chars, book)
    protagonist = get_protagonist_name(book, chars)
    names = [c.name for c in chars if c.name]
    written_digest = await build_written_chapters_digest(db, book_id)
    logic = await ensure_narrative_logic(db, book)
    logic_text = format_narrative_logic_text(logic)

    from_order = resolve_revise_from_order(
        chapters,
        from_order_index=from_order_index,
        auto_from_after_written=auto_from_after_written,
    )
    max_order = max(c.order_index for c in chapters)
    sorted_chs = sorted(chapters, key=lambda c: c.order_index)
    locked = [c for c in sorted_chs if c.order_index < from_order]
    tail = [c for c in sorted_chs if c.order_index >= from_order]

    settings = get_settings()
    router = ModelRouter(settings.resolved_model_config_path())
    fs_count = 0
    if from_order > 1 and len(tail) > TAIL_REVISE_BATCH_SIZE:
        revised_count = await _revise_outline_tail_batched(
            db,
            router,
            book,
            book_id,
            chapters,
            volumes,
            locked=locked,
            tail=tail,
            from_order=from_order,
            names=names,
            protagonist=protagonist,
            world=world,
            roster=roster,
            written_digest=written_digest,
            logic_text=logic_text,
            user_feedback=feedback,
            refresh_foreshadowings=refresh_foreshadowings,
        )
        if refresh_foreshadowings:
            fs_r = await db.execute(
                select(Foreshadowing).where(Foreshadowing.book_id == book_id)
            )
            fs_count = len(list(fs_r.scalars().all()))
    else:
        if from_order <= 1:
            prompt = render_template(
                "outline_revise.j2",
                title=book.title,
                genre=book.genre,
                logline=book.logline,
                world_setting=world.era_background if world else "（未设定）",
                protagonist_name=protagonist,
                character_roster=roster,
                written_digest=written_digest[:6000] if written_digest else "",
                narrative_logic_text=logic_text,
                user_feedback=feedback,
                chapter_count=len(chapters),
                current_outline_digest=_format_compact_outline_digest(chapters, volumes, max_chapters=40),
                refresh_foreshadowings=refresh_foreshadowings,
            )
            expected = len(chapters)
        else:
            prompt = _build_tail_revise_prompt(
                book,
                world=world,
                roster=roster,
                protagonist=protagonist,
                written_digest=written_digest,
                logic_text=logic_text,
                user_feedback=feedback,
                from_order=from_order,
                through_order=max_order,
                locked_chapters=locked,
                tail_batch=tail,
                volumes=volumes,
                refresh_foreshadowings=refresh_foreshadowings,
            )
            expected = len(tail)
        data = await _call_outline_llm(
            router, prompt, temperature=0.35, expected_chapters=expected
        )
        revised_count = await _apply_outline_revision_in_place(
            db, book_id, chapters, data, names, protagonist, from_order_index=from_order
        )
        if refresh_foreshadowings:
            if from_order <= 1:
                fs_count = await _replace_book_foreshadowings(db, book_id, data)
            else:
                fs_count = await _merge_tail_foreshadowings(db, book_id, data, from_order)
    meta = dict(book.metadata_ or {})
    meta["last_outline_feedback"] = feedback[:500]
    meta["last_outline_revise_from"] = from_order
    book.metadata_ = meta
    return len(chapters), revised_count, fs_count, from_order


async def generate_arc_chapter_defs(
    router: ModelRouter,
    book: Book,
    arc: ChapterArc,
    *,
    existing: list[dict],
    protagonist: str,
    logic_text: str,
    user_feedback: str = "",
    isolate_stage_context: bool = True,
    stage_isolation_block: str = "",
) -> list[dict]:
    """为单个分阶段规划生成该阶段全部章节大纲定义。"""
    need = arc.chapter_count
    arc_defs: list[dict] = []
    rounds = 0
    while len(arc_defs) < need and rounds < ARC_BATCH_MAX_ROUNDS:
        remaining = need - len(arc_defs)
        batch_size = (
            remaining if remaining <= ARC_WHOLE_MAX else min(SUPPLEMENT_BATCH_SIZE, remaining)
        )
        start_index = arc.start + len(arc_defs)
        extra = await _generate_supplemental_chapters(
            router,
            book,
            existing=existing + arc_defs,
            start_index=start_index,
            count=batch_size,
            protagonist=protagonist,
            logic_text=logic_text,
            arc=arc,
            user_feedback=user_feedback,
            isolate_stage_context=isolate_stage_context,
            stage_isolation_block=stage_isolation_block,
        )
        if not extra:
            rounds += 1
            continue
        arc_defs.extend(extra[:batch_size])
        rounds += 1
    if len(arc_defs) < need:
        raise ValueError(
            f"阶段「{arc.theme}」（第 {arc.start}–{arc.end} 章）仅生成 {len(arc_defs)}/{need} 章，"
            "请简化该阶段描述或稍后重试。"
        )
    return arc_defs[:need]


async def _generate_outline_by_arcs(
    router: ModelRouter,
    book: Book,
    *,
    arcs: list[ChapterArc],
    chapter_count: int,
    protagonist: str,
    logic_text: str,
    user_feedback: str = "",
) -> list[dict]:
    """按用户分阶段规划逐段生成章节大纲（适合百章长篇）。"""
    normalized = expand_arcs_to_target(arcs, chapter_count)
    chapter_defs: list[dict] = []
    for arc in normalized:
        prior = [a for a in normalized if a.end < arc.start]
        extra = sanitize_extra_feedback_for_stage(user_feedback, arc, normalized)
        arc_defs = await generate_arc_chapter_defs(
            router,
            book,
            arc,
            existing=chapter_defs,
            protagonist=protagonist,
            logic_text=logic_text,
            user_feedback=build_stage_user_feedback(arc, extra),
            isolate_stage_context=True,
            stage_isolation_block=build_stage_isolation_block(arc, prior_arcs=prior),
        )
        chapter_defs.extend(arc_defs)
    if len(chapter_defs) < chapter_count:
        chapter_defs = await _ensure_chapter_defs_count(
            router,
            book,
            chapter_defs,
            chapter_count,
            protagonist=protagonist,
            logic_text=logic_text,
            arcs=normalized,
            user_feedback=user_feedback,
        )
    if len(chapter_defs) != chapter_count:
        raise ValueError(
            f"分阶段大纲章数不符：已生成 {len(chapter_defs)} 章，目标 {chapter_count} 章"
        )
    return chapter_defs[:chapter_count]


async def _generate_foreshadowings_for_plan(
    router: ModelRouter,
    book: Book,
    *,
    chapter_count: int,
    arcs: list[ChapterArc],
    logic_text: str,
) -> list[dict]:
    normalized = normalize_arcs_for_generation(arcs)
    prompt = render_template(
        "outline_foreshadowings.j2",
        title=book.title,
        logline=book.logline,
        narrative_logic_text=logic_text,
        chapter_count=chapter_count,
        chapter_arcs=normalized,
    )
    try:
        data = await _call_outline_llm(router, prompt, temperature=0.35)
        return _normalize_foreshadowing_entries(data)
    except Exception as e:
        logger.warning("foreshadowing plan failed: %s", e)
        return []


async def generate_outline_for_book(
    db: AsyncSession,
    book_id: uuid.UUID,
    user_id: uuid.UUID,
    *,
    chapter_count: int | None = None,
    user_feedback: str = "",
) -> int:
    raw_feedback = (user_feedback or "").strip()
    parsed_arcs = parse_chapter_arcs(raw_feedback)
    feedback = strip_arc_lines(raw_feedback)

    inferred = infer_chapter_count_from_arcs(parsed_arcs)
    effective_count = chapter_count if chapter_count is not None else inferred
    if effective_count is not None:
        if effective_count < MIN_CHAPTER_COUNT or effective_count > MAX_CHAPTER_COUNT:
            raise ValueError(
                f"chapter_count 须在 {MIN_CHAPTER_COUNT}–{MAX_CHAPTER_COUNT} 之间"
            )
    if parsed_arcs and effective_count is None:
        raise ValueError("已识别分阶段规划，请填写目标章节数（建议与最后阶段末章一致，如 300）")
    if parsed_arcs and effective_count is not None and inferred is not None:
        if effective_count < inferred:
            raise ValueError(
                f"目标章节数（{effective_count}）小于分阶段规划末章（{inferred}），请将目标章节数设为 {inferred} 或以上"
            )
    plan_arcs = expand_arcs_to_target(parsed_arcs, effective_count) if parsed_arcs and effective_count else []

    book_r = await db.execute(select(Book).where(Book.id == book_id, Book.user_id == user_id))
    book = book_r.scalar_one_or_none()
    if not book:
        raise ValueError("Book not found")

    await ensure_story_cast(db, book_id)

    world_r = await db.execute(select(WorldSetting).where(WorldSetting.book_id == book_id))
    world = world_r.scalar_one_or_none()
    char_r = await db.execute(select(Character).where(Character.book_id == book_id))
    chars = list(char_r.scalars().all())
    roster = format_character_roster(chars, book)
    protagonist = get_protagonist_name(book, chars)
    names = [c.name for c in chars if c.name]
    written_digest = await build_written_chapters_digest(db, book_id)

    logic = await ensure_narrative_logic(db, book)
    logic_text = format_narrative_logic_text(logic)

    settings = get_settings()
    router = ModelRouter(settings.resolved_model_config_path())
    foreshadowing_defs: list[dict] = []

    if plan_arcs and effective_count is not None:
        arc_sum = sum_normalized_arc_chapters(plan_arcs)
        logger.info(
            "outline by arcs book_id=%s chapters=%s arcs=%s arc_sum=%s",
            book_id,
            effective_count,
            len(plan_arcs),
            arc_sum,
        )
        chapter_defs = await _generate_outline_by_arcs(
            router,
            book,
            arcs=plan_arcs,
            chapter_count=effective_count,
            protagonist=protagonist,
            logic_text=logic_text,
            user_feedback=feedback or raw_feedback,
        )
        foreshadowing_defs = await _generate_foreshadowings_for_plan(
            router,
            book,
            chapter_count=effective_count,
            arcs=plan_arcs,
            logic_text=logic_text,
        )
    else:
        prompt = _build_outline_prompt(
            book,
            world,
            roster,
            protagonist,
            effective_count,
            logic_text,
            written_digest,
            user_feedback=feedback,
            arcs=parsed_arcs or None,
        )
        data = await _call_outline_llm(router, prompt)
        chapter_defs = _flatten_chapters(data)
        foreshadowing_defs = _normalize_foreshadowing_entries(data)

        if effective_count is not None:
            chapter_defs = await _ensure_chapter_defs_count(
                router,
                book,
                chapter_defs,
                effective_count,
                protagonist=protagonist,
                logic_text=logic_text,
                arcs=plan_arcs or None,
                user_feedback=feedback or raw_feedback,
            )

    if effective_count is not None and len(chapter_defs) != effective_count:
        raise ValueError(
            f"大纲章数未达标：已规划 {len(chapter_defs)} 章，目标 {effective_count} 章。"
            "请检查 API 配置或适当减少目标章节数后重试。"
        )

    if effective_count is not None:
        meta = dict(book.metadata_ or {})
        meta["target_chapter_count"] = effective_count
        if plan_arcs:
            meta["chapter_arcs"] = arcs_to_metadata(plan_arcs)
        if raw_feedback:
            meta["last_outline_user_feedback"] = raw_feedback[:2000]
        book.metadata_ = meta

    order = await _persist_chapter_defs(
        db, book_id, chapter_defs, names, protagonist, arcs=plan_arcs or None
    )
    fs_count = await _persist_outline_foreshadowings(db, book_id, foreshadowing_defs)
    if fs_count:
        logger.info("outline foreshadowings created book_id=%s count=%s", book_id, fs_count)
    return order
