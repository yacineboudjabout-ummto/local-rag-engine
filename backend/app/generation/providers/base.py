"""LLM provider interface."""

from __future__ import annotations

from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from typing import Any, Literal, Protocol, TypedDict


class Message(TypedDict):
    role: Literal["system", "user", "assistant"]
    content: str


@dataclass(slots=True, frozen=True)
class GenerationOptions:
    temperature: float
    max_tokens: int
    context_window: int
    timeout_seconds: int = 180
    json_schema: dict[str, Any] | None = None  # enforced where the server supports it


@dataclass(slots=True)
class ProviderStatus:
    reachable: bool
    model_available: bool | None = None
    models: list[str] = field(default_factory=list)
    message: str | None = None


class LLMProvider(Protocol):
    name: str
    model: str

    def stream(self, messages: list[Message], options: GenerationOptions) -> AsyncIterator[str]: ...

    async def complete(self, messages: list[Message], options: GenerationOptions) -> str: ...

    async def check(self) -> ProviderStatus: ...
