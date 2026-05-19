from webnovel_model_router.providers.base import BaseProvider
from webnovel_model_router.providers.openai_compat import OpenAICompatProvider

PROVIDER_REGISTRY: dict[str, type[BaseProvider]] = {
    "openai": OpenAICompatProvider,
    "deepseek": OpenAICompatProvider,
    "qwen": OpenAICompatProvider,
    "xiaomi": OpenAICompatProvider,
    "vllm": OpenAICompatProvider,
}


def get_provider(name: str, **kwargs) -> BaseProvider:
    cls = PROVIDER_REGISTRY.get(name, OpenAICompatProvider)
    return cls(provider_name=name, **kwargs)
