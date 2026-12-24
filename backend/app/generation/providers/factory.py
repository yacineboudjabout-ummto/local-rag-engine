"""Creates the provider selected in the settings."""

from __future__ import annotations

from collections.abc import Callable

import httpx

from app.core.errors import LLMNotConfiguredError
from app.core.settings_store import SettingsStore
from app.generation.providers.base import GenerationOptions, LLMProvider
from app.generation.providers.ollama import OllamaProvider
from app.generation.providers.openai_compatible import OpenAICompatibleProvider
from app.models.settings import LLMSettings

ProviderFactory = Callable[[], LLMProvider]


def options_from(settings: LLMSettings) -> GenerationOptions:
    return GenerationOptions(
        temperature=settings.temperature,
        max_tokens=settings.max_tokens,
        context_window=settings.context_window,
        timeout_seconds=settings.timeout_seconds,
    )


def make_provider_factory(client: httpx.AsyncClient, store: SettingsStore) -> ProviderFactory:
    def create() -> LLMProvider:
        settings = store.current.llm
        if settings.provider == "none":
            raise LLMNotConfiguredError(
                "No LLM is configured. Choose Ollama or an OpenAI-compatible server in Settings. "
                "Search, evaluation of retrieval and benchmarks work without one."
            )
        if not settings.model:
            raise LLMNotConfiguredError("No LLM model is selected. Enter its name in Settings.")
        if settings.provider == "ollama":
            return OllamaProvider(client, settings.base_url, settings.model)
        return OpenAICompatibleProvider(client, settings.base_url, settings.model, store.api_key())

    return create
