"""人物关系图纯函数规则（无 DB 依赖，便于单测）。"""

from __future__ import annotations

import json
import uuid
from typing import Any

RELATION_COLORS: dict[str, str] = {
    "emotion": "#ff6ea0",
    "enemy": "#ff4d4f",
    "family": "#d4b106",
    "camp": "#5B8FF9",
    "mentor": "#52c41a",
    "betrayal": "#722ed1",
    "social": "#8c8c8c",
    "unknown": "#8c8c8c",
}

ROLE_SIZES: dict[str, int] = {
    "主角": 100,
    "核心角色": 80,
    "重要配角": 60,
    "普通角色": 40,
}

EMOTION_KEYWORDS = ("恋人", "暧昧", "已婚", "单恋", "前任", "道侣", "情侣", "爱慕")
ENEMY_KEYWORDS = ("仇敌", "敌对", "竞争", "猎杀", "死敌", "宿敌", "仇人")
FAMILY_KEYWORDS = ("父子", "母子", "父女", "母女", "兄妹", "姐弟", "兄弟", "姐妹", "家族", "血缘")
MENTOR_KEYWORDS = ("师徒", "师父", "徒弟", "传授")
BETRAYAL_KEYWORDS = ("背叛", "叛变", "出卖")
CAMP_KEYWORDS = ("同门", "宗门", "帮派", "公司", "王朝", "势力", "阵营", "效忠", "下属", "上司")


def infer_relation_type(relation: str) -> str:
    text = (relation or "").strip()
    if not text:
        return "unknown"
    for kw in BETRAYAL_KEYWORDS:
        if kw in text:
            return "betrayal"
    for kw in ENEMY_KEYWORDS:
        if kw in text:
            return "enemy"
    for kw in EMOTION_KEYWORDS:
        if kw in text:
            return "emotion"
    for kw in FAMILY_KEYWORDS:
        if kw in text:
            return "family"
    for kw in MENTOR_KEYWORDS:
        if kw in text:
            return "mentor"
    for kw in CAMP_KEYWORDS:
        if kw in text:
            return "camp"
    if any(k in text for k in ("同学", "合伙人", "同事", "朋友")):
        return "social"
    return "unknown"


def relation_color(relation_type: str) -> str:
    return RELATION_COLORS.get(relation_type, RELATION_COLORS["unknown"])


def role_level_size(role_level: str) -> int:
    return ROLE_SIZES.get(role_level, 40)


def edge_id(source: str, target: str, relation: str) -> str:
    return f"{source}__{target}__{relation}"


def normalize_string_list(items: Any) -> list[str]:
    """将 LLM 可能返回的 dict/混合列表归一为字符串列表。"""
    if items is None:
        return []
    if isinstance(items, str):
        s = items.strip()
        return [s] if s else []
    if not isinstance(items, list):
        return [str(items).strip()] if str(items).strip() else []

    out: list[str] = []
    for item in items:
        if isinstance(item, str):
            s = item.strip()
            if s:
                out.append(s)
        elif isinstance(item, dict):
            name = (item.get("name") or item.get("label") or "").strip()
            if name:
                out.append(name)
                continue
            src = str(item.get("source") or item.get("from") or "").strip()
            tgt = str(item.get("target") or item.get("to") or "").strip()
            rel = str(item.get("relation") or item.get("type") or "").strip()
            if src and tgt:
                line = f"{src} → {tgt}"
                if rel:
                    line += f"（{rel}）"
                out.append(line)
            elif src:
                out.append(src)
            elif tgt:
                out.append(tgt)
            else:
                out.append(json.dumps(item, ensure_ascii=False)[:120])
        else:
            s = str(item).strip()
            if s:
                out.append(s)
    return out


def json_safe(value: Any) -> Any:
    """递归将 UUID 等类型转为 JSONB 可存储的值。"""
    if isinstance(value, uuid.UUID):
        return str(value)
    if isinstance(value, dict):
        return {k: json_safe(v) for k, v in value.items()}
    if isinstance(value, list):
        return [json_safe(v) for v in value]
    if isinstance(value, tuple):
        return [json_safe(v) for v in value]
    return value


def sanitize_graph_dict(data: dict[str, Any]) -> dict[str, Any]:
    """校验前修正图谱 JSON 中常见 LLM 类型偏差。"""
    out = dict(data)
    pairs = (
        ("mainLoveLine", "main_love_line"),
        ("villainNetwork", "villain_network"),
        ("newCharacters", "new_characters"),
    )
    for key, alt in pairs:
        raw = out.get(key)
        if raw is None and alt in out:
            raw = out.get(alt)
        if raw is not None:
            normalized = normalize_string_list(raw)
            out[key] = normalized
            if alt in out:
                out[alt] = normalized
    return out
