"""AI 接入状态、API Key 页面配置、连接测试."""

from __future__ import annotations

import os

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from app.auth import get_current_user
from app.config import get_settings
from app.models import User
from app.services import ai_config_store as store
from webnovel_model_router import ModelRouter
from webnovel_shared.constants import TaskType

router = APIRouter(prefix="/ai", tags=["ai"])


class ProviderStatus(BaseModel):
    id: str
    name: str
    configured: bool
    default_model: str
    masked_key: str = ""
    base_url: str = ""
    saved_in_file: bool = False


class AiStatusOut(BaseModel):
    ready: bool
    message: str
    providers: list[ProviderStatus]
    features: list[dict[str, str]]


class AiConfigOut(BaseModel):
    ready: bool
    providers: list[ProviderStatus]
    secrets_file: str
    hint: str


class AiConfigSave(BaseModel):
    deepseek_api_key: str | None = Field(None, description="空字符串表示清除，null 表示不修改")
    openai_api_key: str | None = None
    qwen_api_key: str | None = None
    deepseek_base_url: str | None = None
    qwen_base_url: str | None = None


class AiTestRequest(BaseModel):
    provider: str = "deepseek"
    prompt: str = "回复：连接成功"


class AiTestOut(BaseModel):
    ok: bool
    provider: str
    model: str
    reply: str
    error: str = ""


def _key_set(name: str) -> bool:
    v = os.getenv(name, "")
    return bool(v and v not in ("not-set", "change-me", ""))


def _build_status_message(ready: bool) -> str:
    if ready:
        return "至少已配置一个模型 API Key，可使用 AI 功能。"
    return "请在下方填写 API Key 并保存，或在 .env 中配置后重启 API。"


def _features_list() -> list[dict[str, str]]:
    return [
        {"id": "logic", "name": "叙事逻辑观学习", "endpoint": "POST /books/{id}/narrative-logic/study"},
        {"id": "world", "name": "世界观生成", "endpoint": "POST /books/{id}/world/generate"},
        {"id": "outline", "name": "大纲展开", "endpoint": "POST /books/{id}/outline/generate"},
        {"id": "chapter", "name": "章节生成", "endpoint": "POST /chapters/{id}/generate"},
        {"id": "polish", "name": "分级润色", "endpoint": "POST /chapters/{id}/polish"},
        {"id": "style", "name": "文风提取", "endpoint": "POST /books/{id}/style/bootstrap"},
        {"id": "quality", "name": "质量评估", "endpoint": "GET /chapters/{id}/quality-report"},
    ]


@router.get("/config", response_model=AiConfigOut)
async def get_ai_config(user: User = Depends(get_current_user)):
    data = store.get_public_config()
    return AiConfigOut(
        ready=data["ready"],
        providers=[ProviderStatus(**p) for p in data["providers"]],
        secrets_file=data["secrets_file"],
        hint=data["hint"],
    )


@router.put("/config", response_model=AiConfigOut)
async def save_ai_config(body: AiConfigSave, user: User = Depends(get_current_user)):
    updates = body.model_dump(exclude_unset=True)
    data = store.update_config(updates)
    return AiConfigOut(
        ready=data["ready"],
        providers=[ProviderStatus(**p) for p in data["providers"]],
        secrets_file=data["secrets_file"],
        hint=data["hint"],
    )


@router.get("/status", response_model=AiStatusOut)
async def ai_status(user: User = Depends(get_current_user)):
    cfg = store.get_public_config()
    providers = [
        ProviderStatus(
            id=p["id"],
            name=p["name"],
            configured=p["configured"],
            default_model=p["default_model"],
            masked_key=p.get("masked_key", ""),
            base_url=p.get("base_url", ""),
            saved_in_file=p.get("saved_in_file", False),
        )
        for p in cfg["providers"]
    ]
    ready = cfg["ready"]
    return AiStatusOut(
        ready=ready,
        message=_build_status_message(ready),
        providers=providers,
        features=_features_list(),
    )


@router.post("/test", response_model=AiTestOut)
async def ai_test(body: AiTestRequest, user: User = Depends(get_current_user)):
    settings = get_settings()
    router_inst = ModelRouter(settings.resolved_model_config_path())
    try:
        resp = await router_inst.complete(
            TaskType.CONFLICT_IDEAS,
            [{"role": "user", "content": body.prompt}],
            temperature=0.3,
            max_tokens=64,
        )
        return AiTestOut(
            ok=True,
            provider=resp.provider,
            model=resp.model,
            reply=(resp.content or "")[:200],
        )
    except Exception as e:
        return AiTestOut(ok=False, provider=body.provider, model="", reply="", error=str(e))
