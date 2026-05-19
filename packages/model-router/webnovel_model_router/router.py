import logging
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from typing import Any

from webnovel_shared.constants import TaskType

from webnovel_model_router.config import load_model_config
from webnovel_model_router.providers import get_provider
from webnovel_model_router.providers.base import CompletionResult

logger = logging.getLogger(__name__)


@dataclass
class ModelResponse:
    content: str
    model: str
    provider: str
    task: TaskType
    usage: dict[str, int] = field(default_factory=dict)


class ModelRouter:
    def __init__(self, config_path: str | None = None, *, roles: dict[str, Any] | None = None):
        self._config = load_model_config(config_path)
        self._roles = roles if roles is not None else self._config.get("roles") or {}

    def _route(self, task: TaskType) -> tuple[dict, dict | None]:
        routes = self._config.get("routes", {})
        key = task.value if isinstance(task, TaskType) else task
        route = routes.get(key) or routes.get(task)
        if not route:
            route = {
                "primary": {"provider": "deepseek", "model": "deepseek-chat"},
                "fallback": None,
            }
        return route.get("primary", {}), route.get("fallback")

    def creator_provider(self) -> str:
        return str(self._roles.get("creator_provider") or "deepseek")

    def list_reviewers(self) -> list[dict[str, Any]]:
        """返回已配置的评审模型列表（不含主创作模型）。"""
        reviewers = self._roles.get("reviewers")
        if isinstance(reviewers, list) and reviewers:
            return [r for r in reviewers if isinstance(r, dict) and r.get("provider")]
        return []

    async def complete_with_spec(
        self,
        spec: dict[str, Any],
        messages: list[dict[str, str]],
        *,
        temperature: float = 0.3,
        max_tokens: int | None = 2048,
        response_format: dict | None = None,
    ) -> ModelResponse:
        result = await self._call(spec, messages, temperature, max_tokens, response_format)
        return ModelResponse(
            content=result.content,
            model=result.model,
            provider=result.provider,
            task=TaskType.CHAPTER_PEER_REVIEW,
            usage=result.usage,
        )

    async def complete(
        self,
        task: TaskType,
        messages: list[dict[str, str]],
        *,
        stream: bool = False,
        temperature: float = 0.7,
        max_tokens: int | None = None,
        response_format: dict | None = None,
    ) -> ModelResponse | AsyncIterator[str]:
        if stream:
            return self._stream_with_fallback(task, messages, temperature=temperature, max_tokens=max_tokens)
        primary, fallback = self._route(task)
        try:
            result = await self._call(primary, messages, temperature, max_tokens, response_format)
            return ModelResponse(
                content=result.content,
                model=result.model,
                provider=result.provider,
                task=task,
                usage=result.usage,
            )
        except Exception as e:
            logger.warning("Primary model failed for %s: %s", task, e)
            if not fallback:
                raise
            result = await self._call(fallback, messages, temperature, max_tokens, response_format)
            return ModelResponse(
                content=result.content,
                model=result.model,
                provider=result.provider,
                task=task,
                usage=result.usage,
            )

    async def _stream_with_fallback(
        self,
        task: TaskType,
        messages: list[dict[str, str]],
        *,
        temperature: float,
        max_tokens: int | None,
    ) -> AsyncIterator[str]:
        primary, fallback = self._route(task)

        async def _gen(spec: dict) -> AsyncIterator[str]:
            provider = get_provider(spec["provider"])
            async for token in provider.stream(
                messages, spec["model"], temperature=temperature, max_tokens=max_tokens
            ):
                yield token

        try:
            async for token in _gen(primary):
                yield token
        except Exception as e:
            logger.warning("Stream primary failed: %s", e)
            if not fallback:
                raise
            async for token in _gen(fallback):
                yield token

    async def _call(
        self,
        spec: dict[str, Any],
        messages: list[dict[str, str]],
        temperature: float,
        max_tokens: int | None,
        response_format: dict | None,
    ) -> CompletionResult:
        provider = get_provider(spec["provider"])
        return await provider.complete(
            messages,
            spec["model"],
            temperature=temperature,
            max_tokens=max_tokens,
            response_format=response_format,
        )
