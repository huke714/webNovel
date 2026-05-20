"""根据梗概推荐故事类型."""

from __future__ import annotations

import json
import re
from typing import Any

from webnovel_model_router import ModelRouter
from webnovel_prompts import PromptTemplate, render_template
from webnovel_shared.constants import TaskType
from webnovel_shared.genres import (
    BOOK_GENRES,
    GENRE_LABELS,
    genres_catalog_text,
    normalize_genre,
)

_KEYWORD_HINTS: dict[str, list[str]] = {
    "玄幻": ["修炼", "灵气", "境界", "斗气", "武魂", "大陆", "宗门", "魔兽", "血脉", "逆天"],
    "仙侠": ["修仙", "飞升", "渡劫", "仙界", "剑修", "丹药", "法宝", "天道"],
    "都市": ["都市", "总裁", "豪门", "娱乐圈", "商战", "重生归来", "赘婿", "神医"],
    "科幻": ["星际", "机甲", "文明", "外星", "基因", "赛博", "人工智能", "太空"],
    "历史": ["朝廷", "皇帝", "权谋", "架空王朝", "三国", "大明", "清末"],
    "言情": ["恋爱", "甜宠", "虐恋", "婚姻", "青梅", "豪门千金", "追妻"],
    "悬疑": ["凶案", "侦探", "密室", "真相", "凶手", "推理", "惊悚"],
    "游戏": ["网游", "全息", "副本", "公会", "技能栏", "无限流", "电竞"],
    "武侠": ["江湖", "门派", "武林", "侠客", "内功", "剑法"],
    "奇幻": ["魔法", "精灵", "龙族", "骑士", "魔王", "西幻"],
    "军事": ["战争", "特种兵", "谍战", "军营", "指挥官"],
    "体育": ["篮球", "足球", "网球", "奥运", "教练", "联赛"],
    "轻小说": ["二次元", "吐槽", "萌", "番剧感", "异世界转生"],
    "现实": ["原生家庭", "职场成长", "小镇", "现实主义", "群像"],
}


def _heuristic_suggest(logline: str, title: str = "") -> dict[str, Any]:
    text = f"{title} {logline}"
    scores: dict[str, float] = {label: 0.0 for label in GENRE_LABELS}
    for label, words in _KEYWORD_HINTS.items():
        for w in words:
            if w in text:
                scores[label] += 1.0
    ranked = sorted(scores.items(), key=lambda x: (-x[1], x[0]))
    top = [g for g, s in ranked if s > 0][:4]
    if not top:
        top = ["玄幻", "都市", "言情"]
    recommended = top[0]
    candidates = []
    for i, genre in enumerate(top[:4]):
        conf = max(0.35, 0.85 - i * 0.15)
        candidates.append(
            {
                "genre": genre,
                "reason": "根据梗概关键词与题材特征匹配" if i == 0 else "可作为次要风格参考",
                "confidence": round(conf, 2),
            }
        )
    return {"recommended": recommended, "candidates": candidates}


def _parse_json_content(content: str) -> dict[str, Any]:
    text = content.strip()
    if text.startswith("```"):
        text = re.sub(r"^```\w*\n?", "", text)
        text = re.sub(r"\n?```\s*$", "", text)
    return json.loads(text)


async def suggest_genre(
    router: ModelRouter,
    *,
    logline: str,
    title: str = "",
) -> dict[str, Any]:
    logline = (logline or "").strip()
    title = (title or "").strip()
    if not logline:
        return {
            "recommended": "玄幻",
            "candidates": [
                {"genre": "玄幻", "reason": "请先填写梗概；暂用默认类型", "confidence": 0.5},
                {"genre": "都市", "reason": "可稍后根据梗概重新推荐", "confidence": 0.3},
            ],
        }

    prompt = render_template(
        PromptTemplate.GENRE_SUGGEST,
        title=title,
        logline=logline,
        genres_catalog=genres_catalog_text(),
    )
    try:
        resp = await router.complete(
            TaskType.GENRE_SUGGEST,
            [
                {
                    "role": "system",
                    "content": "你是网文策划编辑。只输出合法 JSON，类型名必须严格来自用户给出的列表。",
                },
                {"role": "user", "content": prompt},
            ],
            temperature=0.3,
            response_format={"type": "json_object"},
        )
        data = _parse_json_content(resp.content)
    except Exception:
        return _heuristic_suggest(logline, title)

    recommended = normalize_genre(str(data.get("recommended") or ""))
    raw_candidates = data.get("candidates") or []
    seen: set[str] = set()
    candidates: list[dict[str, Any]] = []

    for item in raw_candidates:
        if not isinstance(item, dict):
            continue
        genre = normalize_genre(str(item.get("genre") or ""))
        if genre not in GENRE_LABELS or genre in seen:
            continue
        seen.add(genre)
        try:
            conf = float(item.get("confidence", 0.5))
        except (TypeError, ValueError):
            conf = 0.5
        candidates.append(
            {
                "genre": genre,
                "reason": str(item.get("reason") or "").strip() or "与梗概元素相符",
                "confidence": max(0.0, min(1.0, conf)),
            }
        )

    if recommended not in GENRE_LABELS:
        fallback = _heuristic_suggest(logline, title)
        recommended = fallback["recommended"]
    if recommended not in seen:
        candidates.insert(
            0,
            {"genre": recommended, "reason": "主推荐类型", "confidence": 0.9},
        )
        seen.add(recommended)

    if len(candidates) < 2:
        return _heuristic_suggest(logline, title)

    candidates.sort(key=lambda x: -x["confidence"])
    return {"recommended": recommended, "candidates": candidates[:4]}
