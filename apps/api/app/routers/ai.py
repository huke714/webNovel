"""AI 接入状态、API Key 页面配置、连接测试."""

from __future__ import annotations

import os
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.auth import get_current_user
from app.config import get_settings
from app.models import User
from app.services import ai_config_store as store
from app.services.mimo_validate import friendly_mimo_api_error, validate_mimo_api_key
from app.services.router_factory import get_model_router
from webnovel_model_router import ModelRouter
from webnovel_model_router.config import load_model_config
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
    xiaomi_api_key: str | None = None
    deepseek_base_url: str | None = None
    qwen_base_url: str | None = None
    xiaomi_base_url: str | None = None


class AiTestRequest(BaseModel):
    provider: str = "deepseek"
    prompt: str = "用一句话回复：AI已连接"
    api_key: str | None = Field(
        None,
        description="可选；传入则临时使用该 Key 测试（无需先保存），不传则使用已保存/环境变量中的 Key",
    )


class AiTestOut(BaseModel):
    ok: bool
    provider: str
    model: str
    reply: str
    error: str = ""


class AiRolesOut(BaseModel):
    creator_provider: str
    reviewer_providers: list[str]
    peer_review_enabled: bool
    reviewers: list[dict[str, str]]
    providers: list[dict[str, Any]]
    ready_for_review: bool


class AiRolesSave(BaseModel):
    creator_provider: str | None = None
    reviewer_providers: list[str] | None = None
    peer_review_enabled: bool | None = None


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
        {"id": "peer_chapter", "name": "章节连续性联合评审", "endpoint": "POST /chapters/{id}/peer-review"},
        {
            "id": "peer_synthesize",
            "name": "评审意见主创理解",
            "endpoint": "POST /chapters/{id}/peer-review/synthesize",
        },
        {"id": "peer_outline", "name": "大纲联合评审", "endpoint": "POST /books/{id}/outline/peer-review"},
    ]


def _yaml_config() -> dict:
    settings = get_settings()
    return load_model_config(settings.resolved_model_config_path())


@router.get("/config", response_model=AiConfigOut)
async def get_ai_config(user: User = Depends(get_current_user)):
    data = store.get_public_config()
    return AiConfigOut(
        ready=data["ready"],
        providers=[ProviderStatus(**p) for p in data["providers"]],
        secrets_file=data["secrets_file"],
        hint=data["hint"],
    )


@router.get("/roles", response_model=AiRolesOut)
async def get_ai_roles(user: User = Depends(get_current_user)):
    data = store.get_roles_public(_yaml_config())
    return AiRolesOut(**data)


@router.put("/roles", response_model=AiRolesOut)
async def save_ai_roles(body: AiRolesSave, user: User = Depends(get_current_user)):
    updates = body.model_dump(exclude_unset=True)
    data = store.update_roles_config(updates, _yaml_config())
    return AiRolesOut(**data)


@router.put("/config", response_model=AiConfigOut)
async def save_ai_config(body: AiConfigSave, user: User = Depends(get_current_user)):
    updates = body.model_dump(exclude_unset=True)
    try:
        data = store.update_config(updates)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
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
    pid = (body.provider or "deepseek").strip().lower()
    if pid not in store.PROVIDER_META:
        return AiTestOut(
            ok=False,
            provider=pid,
            model="",
            reply="",
            error=f"未知模型提供商：{pid}",
        )

    draft_key = (body.api_key or "").strip() or None
    if not draft_key and not store.key_configured(pid):
        name = store.PROVIDER_META[pid]["name"]
        return AiTestOut(
            ok=False,
            provider=pid,
            model="",
            reply="",
            error=f"{name} 未配置 API Key，请先填写并保存，或在测试中传入 api_key",
        )

    if pid == "xiaomi":
        key_to_check = draft_key or os.getenv("XIAOMI_API_KEY") or os.getenv("MIMO_API_KEY") or ""
        try:
            validate_mimo_api_key(key_to_check)
        except ValueError as e:
            return AiTestOut(ok=False, provider=pid, model="", reply="", error=str(e))

    try:
        spec = store.provider_llm_spec(pid)
    except ValueError as e:
        return AiTestOut(ok=False, provider=pid, model="", reply="", error=str(e))

    router_inst = get_model_router()
    try:
        with store.temporary_provider_key(pid, draft_key):
            resp = await router_inst.complete_with_spec(
                spec,
                [{"role": "user", "content": body.prompt}],
                temperature=0.3,
                max_tokens=128,
            )
        return AiTestOut(
            ok=True,
            provider=resp.provider,
            model=resp.model,
            reply=(resp.content or "")[:200],
        )
    except Exception as e:
        err = friendly_mimo_api_error(str(e)) if pid == "xiaomi" else str(e)
        return AiTestOut(
            ok=False,
            provider=pid,
            model=spec.get("model", ""),
            reply="",
            error=err,
        )
