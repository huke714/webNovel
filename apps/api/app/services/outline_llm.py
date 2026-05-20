"""Shared LLM helpers for outline generation/revision."""

from __future__ import annotations

import logging

from app.services.outline_parsing import parse_outline_json
from webnovel_model_router import ModelRouter
from webnovel_shared.constants import TaskType

logger = logging.getLogger(__name__)

OUTLINE_LLM_MAX_TOKENS = 16384

OUTLINE_SYSTEM = (
    "你是网文策划编辑。只输出合法 JSON。"
    "大纲中人物姓名必须严格来自用户名册，禁止自造或改名。"
    "若用户指定章节总数，chapters 数量必须严格等于该数字。"
    "须包含 foreshadowings 数组（可为空），与全书大纲一致。"
    "字符串内禁止未转义双引号与换行；core_events 每条不超过 50 字；务必输出完整闭合的 JSON。"
)

OUTLINE_ARC_STAGE_SYSTEM = (
    OUTLINE_SYSTEM
    + " 当前为分阶段局部生成：仅允许规划指定章节区间内的目录，"
    "必须严格落在本阶段梗概内，禁止提前写入后续阶段或全书终局剧情，"
    "禁止爽点前置与叙事密度失衡（前期章节不得出现全书级高潮）。"
)


async def call_outline_llm(
    router: ModelRouter,
    prompt: str,
    *,
    temperature: float = 0.45,
    expected_chapters: int | None = None,
    system_content: str | None = None,
) -> dict:
    system = system_content or OUTLINE_SYSTEM
    last_error: Exception | None = None
    for temp in (temperature, 0.3):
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
            return parse_outline_json(resp.content, expected_chapters=expected_chapters)
        except Exception as e:
            logger.warning(
                "outline llm call failed temp=%s expected=%s err=%s",
                temp,
                expected_chapters,
                e,
            )
            last_error = e
    raise RuntimeError(f"大纲生成失败：{last_error}")
