"""根据梗概与类型生成多个备选书名."""

from __future__ import annotations

import json
import re
from typing import Any

from webnovel_model_router import ModelRouter
from webnovel_prompts import PromptTemplate, render_template
from webnovel_shared.constants import TaskType
from webnovel_shared.genres import normalize_genre

_SUFFIXES = ("之路", "传说", "纪元", "风云", "崛起", "无双", "归来", "天下")
_GENRE_HINTS: dict[str, list[str]] = {
    "玄幻": ["逆天", "至尊", "神域", "万古"],
    "仙侠": ["剑仙", "飞升", "天道", "长生"],
    "都市": ["重生", "豪门", "神医", "巅峰"],
    "科幻": ["星际", "末世", "机甲", "文明"],
    "言情": ["心动", "蜜爱", "婚约", "余生"],
    "悬疑": ["谜案", "真相", "暗线", "追凶"],
}


def _parse_json_content(content: str) -> dict[str, Any]:
    text = content.strip()
    if text.startswith("```"):
        text = re.sub(r"^```\w*\n?", "", text)
        text = re.sub(r"\n?```\s*$", "", text)
    return json.loads(text)


def _clip_title(title: str) -> str:
    t = re.sub(r"\s+", "", (title or "").strip())
    t = re.sub(r"[《》「」\"']", "", t)
    if len(t) > 20:
        t = t[:20]
    return t


def _heuristic_suggest(logline: str, genre: str, current_title: str = "") -> dict[str, Any]:
    genre = normalize_genre(genre)
    logline = (logline or "").strip()
    hints = _GENRE_HINTS.get(genre, ["传奇", "命运"])
    seeds: list[str] = []
    if logline:
        m = re.search(r"([\u4e00-\u9fff]{2,4})之[\u4e00-\u9fff]{1,4}", logline)
        if m:
            seeds.append(m.group(1))
        for chunk in re.findall(r"[\u4e00-\u9fff]{2,4}", logline):
            if chunk not in ("一个", "这位", "那种", "他们", "我们", "开始", "终于"):
                seeds.append(chunk)
                if len(seeds) >= 4:
                    break
    if not seeds:
        seeds = hints[:2]

    titles: list[str] = []
    if current_title:
        titles.append(_clip_title(current_title))
    for s in seeds[:3]:
        for suf in _SUFFIXES[:3]:
            titles.append(f"{s}{suf}")
    for h in hints:
        titles.append(f"{h}{_SUFFIXES[len(titles) % len(_SUFFIXES)]}")

    seen: set[str] = set()
    candidates: list[dict[str, Any]] = []
    for i, t in enumerate(titles):
        t = _clip_title(t)
        if not t or t in seen or len(t) < 2:
            continue
        seen.add(t)
        candidates.append(
            {
                "title": t,
                "reason": "根据梗概关键词与类型惯例生成",
                "confidence": round(max(0.4, 0.9 - i * 0.08), 2),
            }
        )
        if len(candidates) >= 6:
            break

    if not candidates:
        candidates = [{"title": f"{genre}故事", "reason": "默认占位", "confidence": 0.5}]

    return {"recommended": candidates[0]["title"], "candidates": candidates}


async def suggest_titles(
    router: ModelRouter,
    *,
    logline: str,
    genre: str = "玄幻",
    current_title: str = "",
) -> dict[str, Any]:
    logline = (logline or "").strip()
    genre = normalize_genre(genre)
    current_title = _clip_title(current_title)

    if not logline:
        return {
            "recommended": current_title or "未命名作品",
            "candidates": [
                {
                    "title": current_title or "未命名作品",
                    "reason": "请先填写梗概以生成更贴切的书名",
                    "confidence": 0.5,
                },
            ],
        }

    prompt = render_template(
        PromptTemplate.TITLE_SUGGEST,
        genre=genre,
        logline=logline,
        current_title=current_title,
    )
    try:
        resp = await router.complete(
            TaskType.TITLE_SUGGEST,
            [
                {
                    "role": "system",
                    "content": "你是资深网文策划。只输出合法 JSON。书名为中文网文标题，简洁有吸引力。",
                },
                {"role": "user", "content": prompt},
            ],
            temperature=0.75,
            response_format={"type": "json_object"},
        )
        data = _parse_json_content(resp.content)
    except Exception:
        return _heuristic_suggest(logline, genre, current_title)

    recommended = _clip_title(str(data.get("recommended") or ""))
    seen: set[str] = set()
    candidates: list[dict[str, Any]] = []

    for item in data.get("candidates") or []:
        if not isinstance(item, dict):
            continue
        t = _clip_title(str(item.get("title") or ""))
        if not t or len(t) < 2 or t in seen:
            continue
        seen.add(t)
        try:
            conf = float(item.get("confidence", 0.5))
        except (TypeError, ValueError):
            conf = 0.5
        candidates.append(
            {
                "title": t,
                "reason": str(item.get("reason") or "").strip() or "与梗概主题相符",
                "confidence": max(0.0, min(1.0, conf)),
            }
        )

    if recommended and recommended not in seen:
        candidates.insert(
            0,
            {"title": recommended, "reason": "主推荐", "confidence": 0.95},
        )
        seen.add(recommended)
    elif not recommended and candidates:
        recommended = candidates[0]["title"]

    if len(candidates) < 3:
        return _heuristic_suggest(logline, genre, current_title)

    candidates.sort(key=lambda x: -x["confidence"])
    if not recommended:
        recommended = candidates[0]["title"]
    return {"recommended": recommended, "candidates": candidates[:8]}
