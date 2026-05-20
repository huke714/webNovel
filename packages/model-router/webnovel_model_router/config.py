from pathlib import Path
from typing import Any

import yaml

from webnovel_shared.constants import TaskType

DEFAULT_CONFIG: dict[str, Any] = {
    "routes": {
        TaskType.CHAPTER_GENERATE: {
            "primary": {"provider": "deepseek", "model": "deepseek-chat"},
            "fallback": {"provider": "openai", "model": "gpt-4o-mini"},
        },
        TaskType.OUTLINE_EXPAND: {
            "primary": {"provider": "deepseek", "model": "deepseek-chat"},
            "fallback": {"provider": "openai", "model": "gpt-4o-mini"},
        },
        TaskType.CONSISTENCY_CHECK: {
            "primary": {"provider": "deepseek", "model": "deepseek-chat"},
            "fallback": {"provider": "openai", "model": "gpt-4o-mini"},
        },
        TaskType.POLISH_L1: {
            "primary": {"provider": "deepseek", "model": "deepseek-chat"},
            "fallback": None,
        },
        TaskType.POLISH_L2: {
            "primary": {"provider": "deepseek", "model": "deepseek-chat"},
            "fallback": {"provider": "openai", "model": "gpt-4o-mini"},
        },
        TaskType.POLISH_L3: {
            "primary": {"provider": "deepseek", "model": "deepseek-chat"},
            "fallback": {"provider": "openai", "model": "gpt-4o-mini"},
        },
        TaskType.POLISH_L4: {
            "primary": {"provider": "openai", "model": "gpt-4o-mini"},
            "fallback": {"provider": "deepseek", "model": "deepseek-chat"},
        },
        TaskType.QUALITY_EVAL: {
            "primary": {"provider": "deepseek", "model": "deepseek-chat"},
            "fallback": None,
        },
        TaskType.TRAINING_DATA_GEN: {
            "primary": {"provider": "deepseek", "model": "deepseek-chat"},
            "fallback": {"provider": "openai", "model": "gpt-4o-mini"},
        },
        TaskType.STYLE_EXTRACT: {
            "primary": {"provider": "deepseek", "model": "deepseek-chat"},
            "fallback": None,
        },
        TaskType.WORLD_GENERATE: {
            "primary": {"provider": "deepseek", "model": "deepseek-chat"},
            "fallback": None,
        },
        TaskType.NARRATIVE_LOGIC_STUDY: {
            "primary": {"provider": "deepseek", "model": "deepseek-chat"},
            "fallback": {"provider": "openai", "model": "gpt-4o-mini"},
        },
        TaskType.CHARACTER_GENERATE: {
            "primary": {"provider": "deepseek", "model": "deepseek-chat"},
            "fallback": None,
        },
        TaskType.CHARACTER_GRAPH: {
            "primary": {"provider": "deepseek", "model": "deepseek-chat"},
            "fallback": None,
        },
        TaskType.CONFLICT_IDEAS: {
            "primary": {"provider": "deepseek", "model": "deepseek-chat"},
            "fallback": None,
        },
        TaskType.CHAPTER_PEER_REVIEW: {
            "primary": {"provider": "openai", "model": "gpt-4o-mini"},
            "fallback": {"provider": "qwen", "model": "qwen-max"},
        },
        TaskType.OUTLINE_PEER_REVIEW: {
            "primary": {"provider": "openai", "model": "gpt-4o-mini"},
            "fallback": {"provider": "qwen", "model": "qwen-max"},
        },
    },
    "roles": {
        "creator_provider": "deepseek",
        "reviewer_providers": ["openai", "qwen", "xiaomi"],
        "peer_review_enabled": True,
    },
}


def load_model_config(path: str | Path | None = None) -> dict[str, Any]:
    if path is None:
        return DEFAULT_CONFIG.copy()
    p = Path(path)
    if not p.exists():
        return DEFAULT_CONFIG.copy()
    with p.open(encoding="utf-8") as f:
        data = yaml.safe_load(f) or {}
    merged = DEFAULT_CONFIG.copy()
    merged["routes"].update(data.get("routes", {}))
    if "roles" in data:
        roles = dict(merged.get("roles") or {})
        roles.update(data["roles"] or {})
        merged["roles"] = roles
    return merged
