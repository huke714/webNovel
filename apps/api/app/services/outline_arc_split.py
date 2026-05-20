"""按世界观与目标章数，由 AI 自动拆分分阶段规划。"""

from __future__ import annotations

import json
import logging
import re
from typing import Any

from app.models import Book, WorldSetting
from app.services.outline_arc_plan import (
    ChapterArc,
    normalize_arcs_for_generation,
    rebalance_arcs_to_target,
)
from webnovel_model_router import ModelRouter
from webnovel_prompts import PromptTemplate, render_template
from webnovel_shared.constants import TaskType

logger = logging.getLogger(__name__)

_ARC_SPLIT_SYSTEM = (
    "你是网文策划编辑。只输出合法 JSON。"
    "须将全书拆分为若干连续阶段；每阶段含 start、end、theme、milestones、closing_hook。"
    "各阶段章数之和必须等于用户指定的全书章数。"
    "milestones 须为可执行的具体情节点，theme 须贴合梗概与世界观。"
)

_MIN_ARCS = 2
_MAX_ARCS = 12


def _format_world(world: WorldSetting | None) -> str:
    if not world:
        return "（尚未生成世界观；请主要依据梗概与叙事逻辑观拆分）"
    return (
        f"时代：{world.era_background}\n"
        f"力量体系：{world.power_system}\n"
        f"势力：{world.factions}\n"
        f"规则：{world.key_rules}"
    )


def _extract_json_object(text: str) -> dict[str, Any]:
    raw = (text or "").strip()
    if not raw:
        raise ValueError("模型返回为空")
    try:
        data = json.loads(raw)
        if isinstance(data, dict):
            return data
    except json.JSONDecodeError:
        pass
    match = re.search(r"\{[\s\S]*\}", raw)
    if not match:
        raise ValueError("无法解析阶段拆分 JSON")
    data = json.loads(match.group(0))
    if not isinstance(data, dict):
        raise ValueError("阶段拆分结果须为 JSON 对象")
    return data


def parse_arcs_from_llm_payload(data: dict[str, Any]) -> list[ChapterArc]:
    raw_arcs = data.get("arcs")
    if not isinstance(raw_arcs, list) or not raw_arcs:
        raise ValueError("模型未返回 arcs 数组")
    arcs: list[ChapterArc] = []
    for item in raw_arcs:
        if not isinstance(item, dict):
            continue
        try:
            start = int(item["start"])
            end = int(item["end"])
            theme = str(item.get("theme") or "").strip()
        except (KeyError, TypeError, ValueError):
            continue
        if start < 1 or end < start or not theme:
            continue
        raw_ms = item.get("milestones")
        milestones: tuple[str, ...] = ()
        if isinstance(raw_ms, list):
            milestones = tuple(str(m).strip() for m in raw_ms if str(m).strip())[:8]
        if len(milestones) < 2:
            milestones = (
                f"{theme}（开篇）",
                f"{theme}（发展与转折）",
                f"{theme}（本阶段收束）",
            )
        arcs.append(
            ChapterArc(
                start=start,
                end=end,
                theme=theme,
                milestones=milestones,
                closing_hook=str(item.get("closing_hook") or "").strip(),
            )
        )
    if not arcs:
        raise ValueError("模型返回的阶段无效或缺少 theme")
    return arcs


def validate_ai_arcs(arcs: list[ChapterArc], target: int) -> list[ChapterArc]:
    normalized = normalize_arcs_for_generation(arcs)
    if not normalized:
        raise ValueError("阶段规划无效")
    if len(normalized) < _MIN_ARCS:
        raise ValueError(f"阶段过少（至少 {_MIN_ARCS} 个阶段）")
    if len(normalized) > _MAX_ARCS:
        raise ValueError(f"阶段过多（最多 {_MAX_ARCS} 个阶段）")
    balanced = rebalance_arcs_to_target(normalized, target)
    if not balanced:
        raise ValueError("无法将阶段规划对齐至目标章数")
    total = sum(a.chapter_count for a in balanced)
    if total != target:
        raise ValueError(f"阶段章数合计为 {total}，与目标 {target} 不符")
    if balanced[0].start != 1 or balanced[-1].end != target:
        raise ValueError("阶段须覆盖第 1 章至目标末章")
    for arc in balanced:
        if arc.chapter_count > 40:
            raise ValueError(
                f"第 {arc.start}–{arc.end} 章阶段过长（{arc.chapter_count} 章），请重新拆分或增加阶段数"
            )
    return balanced


async def split_arcs_with_ai(
    router: ModelRouter,
    book: Book,
    world: WorldSetting | None,
    *,
    narrative_logic_text: str,
    chapter_count: int,
    user_feedback: str = "",
) -> list[ChapterArc]:
    """调用 LLM，按世界观与目标章数生成分阶段规划。"""
    if not (book.logline or "").strip() and not world:
        raise ValueError("请先生成世界观或填写梗概，以便 AI 拆分阶段")

    prompt = render_template(
        PromptTemplate.OUTLINE_ARC_SPLIT,
        title=book.title or "未命名",
        genre=book.genre or "未分类",
        logline=book.logline or "",
        world_setting=_format_world(world),
        narrative_logic_text=(narrative_logic_text or "").strip() or "（未建立叙事逻辑观）",
        chapter_count=chapter_count,
        user_feedback=(user_feedback or "").strip(),
    )

    last_error: Exception | None = None
    for attempt, temp in enumerate([0.4, 0.25]):
        try:
            resp = await router.complete(
                TaskType.OUTLINE_EXPAND,
                [
                    {"role": "system", "content": _ARC_SPLIT_SYSTEM},
                    {"role": "user", "content": prompt},
                ],
                temperature=temp,
                max_tokens=4096,
                response_format={"type": "json_object"},
            )
            data = _extract_json_object(resp.content)
            parsed = parse_arcs_from_llm_payload(data)
            return validate_ai_arcs(parsed, chapter_count)
        except ValueError as e:
            last_error = e
            logger.warning("arc split parse failed attempt=%s: %s", attempt, e)
        except Exception as e:
            last_error = e
            logger.warning("arc split llm failed attempt=%s: %s", attempt, e)
    if last_error:
        raise last_error
    raise RuntimeError("阶段拆分调用失败")
