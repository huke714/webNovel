"""本地 AI API Key 存储（页面配置，写入 data/ai_secrets.json，不提交 Git）."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

PROVIDER_META: dict[str, dict[str, str]] = {
    "deepseek": {
        "name": "DeepSeek",
        "env_key": "DEEPSEEK_API_KEY",
        "env_base": "DEEPSEEK_BASE_URL",
        "default_base": "https://api.deepseek.com",
        "default_model": "deepseek-chat",
    },
    "openai": {
        "name": "OpenAI",
        "env_key": "OPENAI_API_KEY",
        "env_base": "",
        "default_base": "",
        "default_model": "gpt-4o-mini",
    },
    "qwen": {
        "name": "通义千问",
        "env_key": "QWEN_API_KEY",
        "env_base": "QWEN_BASE_URL",
        "default_base": "https://dashscope.aliyuncs.com/compatible-mode/v1",
        "default_model": "qwen-max",
    },
}

INVALID_KEY_VALUES = frozenset({"", "not-set", "change-me"})


def _project_root() -> Path:
    return Path(__file__).resolve().parents[4]


def secrets_path() -> Path:
    return _project_root() / "data" / "ai_secrets.json"


def _mask_key(key: str) -> str:
    if not key or len(key) < 8:
        return "****"
    return f"{key[:4]}****{key[-4:]}"


def _is_valid_key(value: str | None) -> bool:
    return bool(value and value.strip() not in INVALID_KEY_VALUES)


def load_file() -> dict[str, Any]:
    path = secrets_path()
    if not path.exists():
        return {"providers": {}}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return {"providers": {}}


def save_file(data: dict[str, Any]) -> None:
    path = secrets_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def apply_to_env(data: dict[str, Any] | None = None) -> None:
    """将已保存的密钥注入进程环境变量，供 ModelRouter 立即使用。"""
    data = data if data is not None else load_file()
    for pid, meta in PROVIDER_META.items():
        cfg = data.get("providers", {}).get(pid, {})
        env_key = meta["env_key"]
        api_key = cfg.get("api_key")
        if _is_valid_key(api_key):
            os.environ[env_key] = api_key.strip()
        base = cfg.get("base_url") or meta.get("default_base")
        env_base = meta.get("env_base")
        if env_base and base:
            os.environ[env_base] = base


def sanitize_env() -> None:
    """移除 .env 中的占位/空密钥，避免覆盖页面保存的有效 Key。"""
    for meta in PROVIDER_META.values():
        env_key = meta["env_key"]
        if env_key in os.environ and not _is_valid_key(os.environ.get(env_key)):
            os.environ.pop(env_key, None)


def load_on_startup() -> None:
    """启动时加载本地 secrets 文件（覆盖同名字段）。"""
    sanitize_env()
    data = load_file()
    apply_to_env(data)


def key_configured(provider_id: str) -> bool:
    meta = PROVIDER_META[provider_id]
    return _is_valid_key(os.getenv(meta["env_key"]))


def get_public_config() -> dict[str, Any]:
    """返回可展示给前端的配置（密钥脱敏）。"""
    file_data = load_file()
    providers_out = []
    for pid, meta in PROVIDER_META.items():
        file_cfg = file_data.get("providers", {}).get(pid, {})
        env_val = os.getenv(meta["env_key"], "")
        configured = _is_valid_key(env_val)
        masked = _mask_key(env_val) if configured else ""
        if configured and masked == "****":
            masked = "已配置"
        providers_out.append(
            {
                "id": pid,
                "name": meta["name"],
                "configured": configured,
                "masked_key": masked,
                "default_model": meta["default_model"],
                "base_url": os.getenv(meta["env_base"], "") if meta.get("env_base") else "",
                "saved_in_file": _is_valid_key(file_cfg.get("api_key")),
            }
        )
    ready = any(p["configured"] for p in providers_out)
    return {
        "ready": ready,
        "providers": providers_out,
        "secrets_file": str(secrets_path()),
        "hint": "密钥保存在本地 data/ai_secrets.json，仅本机有效，不会提交到 Git。",
    }


def update_config(updates: dict[str, Any]) -> dict[str, Any]:
    """
    updates 示例:
    {
      "deepseek_api_key": "sk-xxx" | "" 清除 | null 不修改,
      "openai_api_key": ...,
      "qwen_api_key": ...,
      "deepseek_base_url": optional,
    }
    """
    data = load_file()
    if "providers" not in data:
        data["providers"] = {}

    field_map = {
        "deepseek_api_key": ("deepseek", "api_key"),
        "deepseek_base_url": ("deepseek", "base_url"),
        "openai_api_key": ("openai", "api_key"),
        "qwen_api_key": ("qwen", "api_key"),
        "qwen_base_url": ("qwen", "base_url"),
    }

    for field, (pid, attr) in field_map.items():
        if field not in updates:
            continue
        value = updates[field]
        if value is None:
            continue
        if pid not in data["providers"]:
            data["providers"][pid] = {}
        if value == "":
            data["providers"][pid].pop(attr, None)
            env_name = PROVIDER_META[pid]["env_key"]
            if attr == "api_key" and env_name in os.environ:
                os.environ.pop(env_name, None)
        else:
            data["providers"][pid][attr] = value.strip()
            if attr == "api_key":
                os.environ[PROVIDER_META[pid]["env_key"]] = value.strip()
            elif attr == "base_url" and PROVIDER_META[pid].get("env_base"):
                os.environ[PROVIDER_META[pid]["env_base"]] = value.strip()

    save_file(data)
    apply_to_env(data)
    return get_public_config()
