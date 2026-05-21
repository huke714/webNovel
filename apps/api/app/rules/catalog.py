"""Load and merge YAML genre rule packs for diagnosis + NovelConfig."""

from __future__ import annotations

from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml

from app.models import Book

PACKS_DIR = Path(__file__).resolve().parent / "packs"
RULES_VERSION = "packs-2025.05"


@dataclass
class GenrePack:
    id: str
    label: str
    inherits: list[str] = field(default_factory=list)
    genre_keywords: list[str] = field(default_factory=list)
    weights: dict[str, float] = field(default_factory=dict)
    config_patch: dict[str, Any] = field(default_factory=dict)
    rhythm_rules: list[str] = field(default_factory=list)


def _deep_merge(base: dict[str, Any], patch: dict[str, Any]) -> dict[str, Any]:
    out = dict(base)
    for key, value in patch.items():
        if key in out and isinstance(out[key], dict) and isinstance(value, dict):
            out[key] = _deep_merge(out[key], value)
        elif key in out and isinstance(out[key], list) and isinstance(value, list):
            out[key] = list(out[key]) + [v for v in value if v not in out[key]]
        else:
            out[key] = value
    return out


def _load_raw_pack(pack_id: str, *, _stack: frozenset[str] | None = None) -> dict[str, Any]:
    stack = _stack or frozenset()
    if pack_id in stack:
        raise ValueError(f"Circular pack inheritance: {pack_id}")
    path = PACKS_DIR / f"{pack_id}.yaml"
    if not path.is_file() and pack_id.endswith("_webnovel"):
        path = PACKS_DIR / "base.yaml"
    if pack_id == "base_webnovel":
        path = PACKS_DIR / "base.yaml"
    if not path.is_file():
        path = PACKS_DIR / f"{pack_id}.yaml"
    if not path.is_file():
        return {"id": pack_id, "label": pack_id, "config_patch": {}, "weights": {}}
    raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    merged: dict[str, Any] = {
        "id": raw.get("id", pack_id),
        "label": raw.get("label", pack_id),
        "genre_keywords": [],
        "inherits": [],
        "weights": {},
        "config_patch": {},
    }
    for parent in raw.get("inherits") or []:
        parent_id = str(parent)
        parent_raw = _load_raw_pack(parent_id, _stack=stack | {pack_id})
        merged["genre_keywords"] = list(
            dict.fromkeys(merged["genre_keywords"] + parent_raw.get("genre_keywords", []))
        )
        merged["weights"] = {**parent_raw.get("weights", {}), **merged["weights"]}
        merged["config_patch"] = _deep_merge(
            parent_raw.get("config_patch", {}),
            merged["config_patch"],
        )
    merged["genre_keywords"] = list(
        dict.fromkeys(merged["genre_keywords"] + list(raw.get("genre_keywords") or []))
    )
    merged["weights"] = {**merged["weights"], **dict(raw.get("weights") or {})}
    merged["config_patch"] = _deep_merge(merged["config_patch"], dict(raw.get("config_patch") or {}))
    merged["inherits"] = list(raw.get("inherits") or [])
    return merged


@lru_cache(maxsize=32)
def get_pack(pack_id: str) -> GenrePack:
    raw = _load_raw_pack(pack_id)
    patch = dict(raw.get("config_patch") or {})
    rhythm = list(patch.pop("rhythm_rules", []) or [])
    return GenrePack(
        id=str(raw.get("id", pack_id)),
        label=str(raw.get("label", pack_id)),
        inherits=list(raw.get("inherits") or []),
        genre_keywords=[str(k) for k in raw.get("genre_keywords") or []],
        weights={str(k): float(v) for k, v in (raw.get("weights") or {}).items()},
        config_patch=patch,
        rhythm_rules=rhythm,
    )


def _all_pack_files() -> list[Path]:
    return sorted(PACKS_DIR.glob("*.yaml"))


@lru_cache(maxsize=1)
def list_pack_ids() -> tuple[str, ...]:
    ids: list[str] = []
    for path in _all_pack_files():
        raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        ids.append(str(raw.get("id") or path.stem))
    return tuple(ids)


def resolve_pack_id_for_book(book: Book) -> str:
    blob = (
        f"{getattr(book, 'genre', '') or ''} "
        f"{getattr(book, 'logline', '') or ''} "
        f"{getattr(book, 'title', '') or ''}"
    ).lower()
    best_id = "base_webnovel"
    best_score = 0
    for pack_id in list_pack_ids():
        if pack_id == "base_webnovel":
            continue
        pack = get_pack(pack_id)
        score = sum(1 for kw in pack.genre_keywords if kw.lower() in blob)
        if score > best_score:
            best_score = score
            best_id = pack.id
    if best_score == 0:
        if any(k in blob for k in ("女", "宅斗", "宫斗", "古言")):
            return "female_frequency"
        if any(k in blob for k in ("男", "玄幻", "仙侠")):
            return "xuanhuan"
    return best_id


def apply_pack_config_patch(data: dict[str, Any], book: Book) -> dict[str, Any]:
    pack_id = resolve_pack_id_for_book(book)
    pack = get_pack(pack_id)
    merged = _deep_merge(data, pack.config_patch)
    if pack.rhythm_rules:
        existing = list(merged.get("rhythm_rules") or [])
        merged["rhythm_rules"] = list(dict.fromkeys(existing + pack.rhythm_rules))
    merged["novel_type"] = merged.get("novel_type") or getattr(book, "genre", "") or "网文"
    merged["_diagnosis_pack_id"] = pack.id
    merged["_diagnosis_pack_label"] = pack.label
    return merged


@dataclass
class ActiveRuleContext:
    pack_id: str
    pack_label: str
    pack_ids: list[str]
    weights: dict[str, float]
    rules_version: str = RULES_VERSION


class GenrePackCatalog:
    def resolve(self, book: Book) -> ActiveRuleContext:
        pack_id = resolve_pack_id_for_book(book)
        pack = get_pack(pack_id)
        chain = [pack_id]
        for parent in pack.inherits:
            if parent not in chain:
                chain.append(parent)
        if "base_webnovel" not in chain:
            chain.append("base_webnovel")
        weights: dict[str, float] = {}
        for pid in reversed(chain):
            weights.update(get_pack(pid).weights)
        weights.update(pack.weights)
        return ActiveRuleContext(
            pack_id=pack.id,
            pack_label=pack.label,
            pack_ids=chain,
            weights=weights,
        )


@lru_cache(maxsize=1)
def get_genre_pack_catalog() -> GenrePackCatalog:
    return GenrePackCatalog()
