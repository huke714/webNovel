from __future__ import annotations

import json
import re
import uuid
from typing import Any

from app.models import Character
from pydantic import BaseModel, Field

from webnovel_shared.schemas import ChapterGenerateResult


class CharacterStateUpdateItem(BaseModel):
    character_id: str
    changes: dict[str, Any] = Field(default_factory=dict)


def format_generation_error(err: Exception | None) -> str:
    if err is None:
        return "章节生成失败，请稍后重试。"
    msg = str(err)
    if "401" in msg or "Authentication" in msg or "invalid_api_key" in msg.lower():
        return "API Key 无效或未配置。请打开「AI 接入设置」填写并保存有效的 DeepSeek / OpenAI Key 后重试。"
    if "未配置" in msg and "API Key" in msg:
        return msg
    return f"章节生成失败：{msg}"


def strip_json_fence(text: str) -> str:
    raw = (text or "").strip()
    if raw.startswith("```"):
        raw = re.sub(r"^```\w*\n?", "", raw)
        raw = re.sub(r"\n?```\s*$", "", raw)
    return raw.strip()


def parse_json(text: str) -> Any:
    return json.loads(strip_json_fence(text))


def _character_id_lookup(characters: list[Character]) -> dict[str, uuid.UUID]:
    lookup: dict[str, uuid.UUID] = {}
    for c in characters:
        lookup[str(c.id)] = c.id
        name = c.name.strip()
        if name:
            lookup[name] = c.id
    return lookup


def _resolve_character_id(raw: Any, lookup: dict[str, uuid.UUID]) -> uuid.UUID | None:
    if raw is None:
        return None
    valid_ids = set(lookup.values())
    if not valid_ids:
        return None
    text = str(raw).strip()
    if not text:
        return None
    if text in lookup:
        return lookup[text]
    try:
        parsed = uuid.UUID(text)
        if parsed in valid_ids:
            return parsed
    except ValueError:
        pass
    for name, cid in lookup.items():
        if len(name) > 1 and (name in text or text in name):
            return cid
    return None


def _normalize_chapter_data(data: dict[str, Any], characters: list[Character]) -> dict[str, Any]:
    lookup = _character_id_lookup(characters)
    normalized_updates: list[dict[str, Any]] = []
    for upd in data.get("character_state_updates") or []:
        if not isinstance(upd, dict):
            continue
        raw_id = upd.get("character_id") or upd.get("name") or upd.get("character_name")
        cid = _resolve_character_id(raw_id, lookup)
        if cid is None:
            continue
        changes = upd.get("changes") if isinstance(upd.get("changes"), dict) else {}
        try:
            item = CharacterStateUpdateItem(character_id=str(cid), changes=changes)
            normalized_updates.append(item.model_dump())
        except Exception:
            continue
    data["character_state_updates"] = normalized_updates
    return data


def _drop_invalid_character_updates(
    data: dict[str, Any],
    valid_ids: set[uuid.UUID] | None = None,
) -> dict[str, Any]:
    kept: list[dict[str, Any]] = []
    for upd in data.get("character_state_updates") or []:
        if not isinstance(upd, dict):
            continue
        try:
            parsed = uuid.UUID(str(upd.get("character_id", "")))
        except (ValueError, TypeError):
            continue
        if valid_ids is not None and parsed not in valid_ids:
            continue
        kept.append(upd)
    data["character_state_updates"] = kept
    return data


def parse_chapter_result(
    content: str,
    characters: list[Character] | None = None,
) -> ChapterGenerateResult:
    chars = characters or []
    lookup = _character_id_lookup(chars)
    valid_ids = set(lookup.values())
    data = parse_json(content)
    data = _normalize_chapter_data(data, chars)
    data = _drop_invalid_character_updates(data, valid_ids)
    return ChapterGenerateResult.model_validate(data)


def parse_chapter_result_slow(
    content: str,
    characters: list[Character] | None = None,
) -> ChapterGenerateResult:
    chars = characters or []
    lookup = _character_id_lookup(chars)
    valid_ids = set(lookup.values())
    try:
        data = parse_json(content)
    except ValueError:
        raw = strip_json_fence(content)
        if "【本章完】" in raw:
            raw = raw.split("【本章完】")[0].strip()
        data = {
            "content": raw,
            "summary": "",
            "new_foreshadowing": [],
            "resolved_foreshadowing_ids": [],
            "character_state_updates": [],
            "emotion_curve_actual": [],
        }
    text = str(data.get("content") or "")
    if "【本章完】" in text:
        text = text.split("【本章完】")[0].strip()
    data["content"] = text
    data.pop("title", None)
    data.setdefault("title", "")
    data.setdefault("summary", "")
    data = _normalize_chapter_data(data, chars)
    data = _drop_invalid_character_updates(data, valid_ids)
    if not (data.get("content") or "").strip():
        raise ValueError("模型未返回章节正文")
    return ChapterGenerateResult.model_validate(data)
