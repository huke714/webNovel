import os
from collections.abc import AsyncIterator
from typing import Any

import httpx
from openai import AsyncOpenAI

from webnovel_model_router.providers.base import BaseProvider, CompletionResult

_INVALID_API_KEYS = frozenset({"", "not-set", "change-me", "sk-local"})


def _resolve_api_key(env_name: str, provider_name: str) -> str:
    value = (os.getenv(env_name) or "").strip()
    if provider_name == "xiaomi" and value in _INVALID_API_KEYS:
        value = (os.getenv("MIMO_API_KEY") or "").strip()
    if value in _INVALID_API_KEYS:
        raise ValueError(
            f"未配置 {env_name}（{provider_name}）。"
            f"请在 http://localhost:4440/settings/ai 保存 API Key，或在 .env 中设置后重启 API。"
        )
    return value


_PROVIDER_ENV: dict[str, dict[str, str]] = {
    "openai": {
        "api_key": "OPENAI_API_KEY",
        "base_url": None,
    },
    "deepseek": {
        "api_key": "DEEPSEEK_API_KEY",
        "base_url": "DEEPSEEK_BASE_URL",
    },
    "qwen": {
        "api_key": "QWEN_API_KEY",
        "base_url": "QWEN_BASE_URL",
    },
    "xiaomi": {
        "api_key": "XIAOMI_API_KEY",
        "base_url": "XIAOMI_BASE_URL",
    },
    "vllm": {
        "api_key": "VLLM_API_KEY",
        "base_url": "VLLM_BASE_URL",
    },
}


class OpenAICompatProvider(BaseProvider):
    def _client(self) -> AsyncOpenAI:
        cfg = _PROVIDER_ENV.get(self.provider_name, _PROVIDER_ENV["openai"])
        if self.provider_name == "vllm":
            api_key = (os.getenv(cfg["api_key"]) or "sk-local").strip()
        else:
            api_key = _resolve_api_key(cfg["api_key"], self.provider_name)
        base_url = None
        if cfg.get("base_url"):
            base_url = os.getenv(cfg["base_url"])
        if self.provider_name == "vllm" and not base_url:
            base_url = os.getenv("VLLM_BASE_URL", "http://localhost:8080/v1")
        if self.provider_name == "deepseek" and not base_url:
            base_url = "https://api.deepseek.com"
        if self.provider_name == "qwen" and not base_url:
            base_url = "https://dashscope.aliyuncs.com/compatible-mode/v1"
        if self.provider_name == "xiaomi" and not base_url:
            base_url = "https://api.mimo-v2.com/v1"
        if self.provider_name == "xiaomi":
            # 官方 curl 示例使用 api-key 头；与 Bearer 二选一，避免部分环境仅认 api-key
            http_client = httpx.AsyncClient(
                headers={"api-key": api_key},
                timeout=httpx.Timeout(120.0, connect=30.0),
            )
            return AsyncOpenAI(
                api_key=api_key,
                base_url=base_url,
                http_client=http_client,
            )
        kwargs: dict[str, Any] = {"api_key": api_key}
        if base_url:
            kwargs["base_url"] = base_url
        return AsyncOpenAI(**kwargs)

    async def complete(
        self,
        messages: list[dict[str, str]],
        model: str,
        *,
        temperature: float = 0.7,
        max_tokens: int | None = None,
        response_format: dict | None = None,
    ) -> CompletionResult:
        client = self._client()
        kwargs: dict[str, Any] = {
            "model": model,
            "messages": messages,
            "temperature": temperature,
        }
        if max_tokens:
            kwargs["max_tokens"] = max_tokens
        if response_format:
            kwargs["response_format"] = response_format
        resp = await client.chat.completions.create(**kwargs)
        choice = resp.choices[0]
        usage = {}
        if resp.usage:
            usage = {
                "prompt_tokens": resp.usage.prompt_tokens,
                "completion_tokens": resp.usage.completion_tokens,
                "total_tokens": resp.usage.total_tokens,
            }
        return CompletionResult(
            content=choice.message.content or "",
            model=model,
            provider=self.provider_name,
            usage=usage,
        )

    async def stream(
        self,
        messages: list[dict[str, str]],
        model: str,
        *,
        temperature: float = 0.7,
        max_tokens: int | None = None,
    ) -> AsyncIterator[str]:
        client = self._client()
        kwargs: dict[str, Any] = {
            "model": model,
            "messages": messages,
            "temperature": temperature,
            "stream": True,
        }
        if max_tokens:
            kwargs["max_tokens"] = max_tokens
        stream = await client.chat.completions.create(**kwargs)
        async for chunk in stream:
            delta = chunk.choices[0].delta.content
            if delta:
                yield delta
