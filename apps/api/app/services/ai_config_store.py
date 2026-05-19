"""本地 AI API Key 存储（页面配置，写入 data/ai_secrets.json，不提交 Git）."""

from __future__ import annotations

import json
import os
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator

from app.services.mimo_validate import validate_mimo_api_key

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
    "xiaomi": {
        "name": "小米 MiMo",
        "env_key": "XIAOMI_API_KEY",
        "env_base": "XIAOMI_BASE_URL",
        "default_base": "https://api.mimo-v2.com/v1",
        "default_model": "mimo-v2-flash",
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


DEFAULT_ROLES: dict[str, Any] = {
    "creator_provider": "deepseek",
    "reviewer_providers": ["openai", "qwen", "xiaomi"],
    "peer_review_enabled": True,
}


def load_file() -> dict[str, Any]:
    path = secrets_path()
    if not path.exists():
        return {"providers": {}, "roles": dict(DEFAULT_ROLES)}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if "roles" not in data:
            data["roles"] = dict(DEFAULT_ROLES)
        return data
    except (json.JSONDecodeError, OSError):
        return {"providers": {}, "roles": dict(DEFAULT_ROLES)}


def save_file(data: dict[str, Any]) -> None:
    path = secrets_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def apply_to_env(data: dict[str, Any] | None = None) -> None:
    """将已保存的密钥注入进程环境变量，供 ModelRouter 立即使用。"""
    data = data if data is not None else load_file()
    if _is_valid_key(os.getenv("MIMO_API_KEY")) and not _is_valid_key(os.getenv("XIAOMI_API_KEY")):
        os.environ["XIAOMI_API_KEY"] = os.getenv("MIMO_API_KEY", "").strip()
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
    if provider_id not in PROVIDER_META:
        return False
    meta = PROVIDER_META[provider_id]
    if provider_id == "xiaomi":
        return _is_valid_key(os.getenv(meta["env_key"])) or _is_valid_key(os.getenv("MIMO_API_KEY"))
    return _is_valid_key(os.getenv(meta["env_key"]))


def provider_llm_spec(provider_id: str) -> dict[str, str]:
    """返回 ModelRouter.complete_with_spec 所需的 provider/model。"""
    if provider_id not in PROVIDER_META:
        raise ValueError(f"未知模型提供商：{provider_id}")
    meta = PROVIDER_META[provider_id]
    return {"provider": provider_id, "model": meta["default_model"]}


@contextmanager
def temporary_provider_key(provider_id: str, api_key: str | None) -> Iterator[None]:
    """临时注入 API Key（用于保存前测试），退出后恢复环境变量。"""
    if not api_key or not _is_valid_key(api_key):
        yield
        return
    meta = PROVIDER_META.get(provider_id)
    if not meta:
        yield
        return
    env = meta["env_key"]
    previous = os.environ.get(env)
    os.environ[env] = api_key.strip()
    try:
        yield
    finally:
        if previous is not None:
            os.environ[env] = previous
        else:
            os.environ.pop(env, None)


def get_effective_roles(yaml_config: dict[str, Any] | None = None) -> dict[str, Any]:
    """合并 YAML 与本地 secrets 中的主创作/评审角色配置。"""
    file_data = load_file()
    yaml_roles = (yaml_config or {}).get("roles") or {}
    file_roles = file_data.get("roles") or {}
    creator = file_roles.get("creator_provider") or yaml_roles.get("creator_provider") or DEFAULT_ROLES["creator_provider"]
    enabled = file_roles.get("peer_review_enabled", yaml_roles.get("peer_review_enabled", True))
    reviewer_ids = file_roles.get("reviewer_providers") or yaml_roles.get("reviewer_providers")
    if reviewer_ids is None:
        reviewer_ids = [pid for pid in PROVIDER_META if pid != creator]
    reviewer_specs: list[dict[str, str]] = []
    for pid in reviewer_ids:
        if pid == creator:
            continue
        if not key_configured(pid):
            continue
        meta = PROVIDER_META[pid]
        models_map = file_roles.get("models") or yaml_roles.get("models") or {}
        model = models_map.get(pid) or meta["default_model"]
        reviewer_specs.append(
            {
                "provider": pid,
                "model": model,
                "label": f"{meta['name']} 评审",
            }
        )
    return {
        "creator_provider": creator,
        "reviewers": reviewer_specs,
        "peer_review_enabled": bool(enabled),
    }


def get_roles_public(yaml_config: dict[str, Any] | None = None) -> dict[str, Any]:
    """供前端展示的角色配置（含各 provider 是否可担任评审）。"""
    effective = get_effective_roles(yaml_config)
    providers = []
    for pid, meta in PROVIDER_META.items():
        providers.append(
            {
                "id": pid,
                "name": meta["name"],
                "configured": key_configured(pid),
                "default_model": meta["default_model"],
                "is_creator": pid == effective["creator_provider"],
                "is_reviewer": pid in [r["provider"] for r in effective["reviewers"]],
            }
        )
    return {
        "creator_provider": effective["creator_provider"],
        "reviewer_providers": [r["provider"] for r in effective["reviewers"]],
        "peer_review_enabled": effective["peer_review_enabled"],
        "reviewers": effective["reviewers"],
        "providers": providers,
        "ready_for_review": len(effective["reviewers"]) > 0,
    }


def update_roles_config(updates: dict[str, Any], yaml_config: dict[str, Any] | None = None) -> dict[str, Any]:
    data = load_file()
    if "roles" not in data:
        data["roles"] = dict(DEFAULT_ROLES)
    roles = data["roles"]
    if "creator_provider" in updates and updates["creator_provider"] is not None:
        roles["creator_provider"] = updates["creator_provider"]
    if "reviewer_providers" in updates and updates["reviewer_providers"] is not None:
        roles["reviewer_providers"] = list(updates["reviewer_providers"])
    if "peer_review_enabled" in updates and updates["peer_review_enabled"] is not None:
        roles["peer_review_enabled"] = bool(updates["peer_review_enabled"])
    save_file(data)
    return get_roles_public(yaml_config)


def get_public_config() -> dict[str, Any]:
    """返回可展示给前端的配置（密钥脱敏）。"""
    file_data = load_file()
    providers_out = []
    for pid, meta in PROVIDER_META.items():
        file_cfg = file_data.get("providers", {}).get(pid, {})
        env_val = os.getenv(meta["env_key"], "")
        if pid == "xiaomi" and not _is_valid_key(env_val):
            env_val = os.getenv("MIMO_API_KEY", "")
        configured = key_configured(pid)
        masked = _mask_key(env_val) if configured and env_val else ""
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
        "xiaomi_api_key": ("xiaomi", "api_key"),
        "xiaomi_base_url": ("xiaomi", "base_url"),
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
            stripped = value.strip()
            if pid == "xiaomi" and attr == "api_key":
                validate_mimo_api_key(stripped)
            data["providers"][pid][attr] = stripped
            if attr == "api_key":
                os.environ[PROVIDER_META[pid]["env_key"]] = stripped
            elif attr == "base_url" and PROVIDER_META[pid].get("env_base"):
                os.environ[PROVIDER_META[pid]["env_base"]] = value.strip()

    save_file(data)
    apply_to_env(data)
    return get_public_config()
