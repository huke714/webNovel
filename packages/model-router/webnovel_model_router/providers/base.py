from abc import ABC, abstractmethod
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from typing import Any


@dataclass
class CompletionResult:
    content: str
    model: str
    provider: str
    usage: dict[str, int] = field(default_factory=dict)


class BaseProvider(ABC):
    def __init__(self, provider_name: str, **kwargs: Any):
        self.provider_name = provider_name
        self.kwargs = kwargs

    @abstractmethod
    async def complete(
        self,
        messages: list[dict[str, str]],
        model: str,
        *,
        temperature: float = 0.7,
        max_tokens: int | None = None,
        response_format: dict | None = None,
    ) -> CompletionResult:
        ...

    @abstractmethod
    async def stream(
        self,
        messages: list[dict[str, str]],
        model: str,
        *,
        temperature: float = 0.7,
        max_tokens: int | None = None,
    ) -> AsyncIterator[str]:
        ...
