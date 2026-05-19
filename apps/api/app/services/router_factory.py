"""构造带角色配置的 ModelRouter。"""

from __future__ import annotations

from app.config import get_settings
from app.services import ai_config_store as store
from webnovel_model_router import ModelRouter
from webnovel_model_router.config import load_model_config


def get_model_router() -> ModelRouter:
    settings = get_settings()
    path = settings.resolved_model_config_path()
    config = load_model_config(path)
    roles = store.get_effective_roles(config)
    return ModelRouter(path, roles=roles)
