"""Shared parsing helpers for outline generation JSON payloads."""

from __future__ import annotations

import json
import re


def strip_json_fence(text: str) -> str:
    raw = (text or "").strip()
    if raw.startswith("```"):
        raw = re.sub(r"^```\w*\n?", "", raw)
        raw = re.sub(r"\n?```\s*$", "", raw)
    return raw.strip()


def fix_trailing_commas(raw: str) -> str:
    return re.sub(r",\s*([}\]])", r"\1", raw)


def try_raw_decode_object(raw: str) -> dict | None:
    start = raw.find("{")
    if start < 0:
        return None
    try:
        obj, _end = json.JSONDecoder().raw_decode(raw[start:])
    except json.JSONDecodeError:
        return None
    return obj if isinstance(obj, dict) else None


def salvage_chapters_json(raw: str) -> dict | None:
    """Extract valid chapter objects from truncated JSON chunks."""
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


def flatten_chapters(data: dict) -> list[dict]:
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


def parse_outline_json(text: str, *, expected_chapters: int | None = None) -> dict:
    raw = strip_json_fence(text)
    last_err = "empty response"
    for candidate in (raw, fix_trailing_commas(raw)):
        try:
            data = json.loads(candidate)
            if isinstance(data, dict):
                return data
        except json.JSONDecodeError as e:
            last_err = str(e)
    parsed = try_raw_decode_object(raw)
    if parsed:
        return parsed
    salvaged = salvage_chapters_json(raw)
    if salvaged:
        got = len(flatten_chapters(salvaged))
        if expected_chapters is None or got == expected_chapters:
            return salvaged
        last_err = f"仅解析出 {got} 章，需要 {expected_chapters} 章"
    raise ValueError(
        "模型返回的大纲 JSON 无法解析（可能被截断或含未转义字符）。"
        "请减少单次修订的章节范围，或简化修改意见后重试。"
        f"（{last_err}）"
    )
