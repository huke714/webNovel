"""根据章节正文生成标题."""

from __future__ import annotations

import re

from app.models import Book
from webnovel_model_router import ModelRouter
from webnovel_prompts import PromptTemplate, render_template
from webnovel_shared.constants import TaskType

_TITLE_SYSTEM = (
    "你是番茄女频网文编辑。根据章节正文生成强钩子章标题。"
    "只输出标题本身，2–10 字，突出冲突/反转/爽点预感，不要「第X章」，不要解释。"
)


def _clean_title(raw: str) -> str:
    t = (raw or "").strip()
    t = re.sub(r"^[\"'《【\s]+|[\"'》】\s]+$", "", t)
    t = re.sub(r"^第\s*\d+\s*章[：:\s]*", "", t)
    if "\n" in t:
        t = t.split("\n")[0].strip()
    return t[:30] if t else ""


async def generate_chapter_title_from_content(
    router: ModelRouter,
    book: Book,
    content: str,
    *,
    title_style_hint: str = "",
) -> str:
    plain = re.sub(r"\s+", " ", (content or "").strip())
    if not plain:
        raise ValueError("正文为空，无法生成标题")
    prompt = render_template(
        PromptTemplate.CHAPTER_TITLE_FROM_CONTENT,
        title_style=title_style_hint or "意象式（名词+名词）",
        content=plain[:8000],
    )
    resp = await router.complete(
        TaskType.TITLE_SUGGEST,
        [
            {"role": "system", "content": _TITLE_SYSTEM},
            {"role": "user", "content": prompt},
        ],
        temperature=0.5,
        max_tokens=64,
    )
    title = _clean_title(resp.content)
    if not title:
        raise ValueError("模型未返回有效标题")
    return title


