"""NSE version and gate escalation config from book metadata / novel_config."""

from __future__ import annotations

from typing import Any

DEFAULT_NSE_VERSION = "nse-v1"
NSE_V2 = "nse-v2"


def get_narrative_engine_version(metadata: dict[str, Any] | None) -> str:
    meta = metadata or {}
    return str(meta.get("narrative_engine_version") or DEFAULT_NSE_VERSION).strip() or DEFAULT_NSE_VERSION


def use_event_replay(metadata: dict[str, Any] | None) -> bool:
    return get_narrative_engine_version(metadata) == NSE_V2


def gate_escalation_rules(metadata: dict[str, Any] | None) -> set[str]:
    """Category IDs where warn should be treated as block."""
    meta = metadata or {}
    novel = meta.get("novel_config") or {}
    gate = novel.get("gate") or {}
    raw = gate.get("warn_as_block_categories") or meta.get("gate_warn_as_block") or []
    return {str(c) for c in raw if c}


def timeline_blocking_enabled(metadata: dict[str, Any] | None) -> bool:
    meta = metadata or {}
    novel = meta.get("novel_config") or {}
    gate = novel.get("gate") or {}
    if "timeline_blocking" in gate:
        return bool(gate["timeline_blocking"])
    return bool(meta.get("timeline_blocking", True))
