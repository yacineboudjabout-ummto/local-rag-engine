"""Ollama provider, using its native API so the context window can be set per request."""

from __future__ import annotations

import json
from collections.abc import AsyncIterator
from typing import Any

import httpx

from app.core.errors import LLMError
from app.generation.providers.base import GenerationOptions, Message, ProviderStatus


class OllamaProvider:
    name = "ollama"

    def __init__(self, client: httpx.AsyncClient, base_url: str, model: str) -> None:
        self._client = client
        self._base_url = base_url
        self.model = model

    async def stream(
        self, messages: list[Message], options: GenerationOptions
    ) -> AsyncIterator[str]:
        body = self._body(messages, options, stream=True)
        try:
            async with self._client.stream(
                "POST", f"{self._base_url}/api/chat", json=body, timeout=_timeout(options)
            ) as response:
                if response.status_code != 200:
                    await response.aread()
                    raise self._error(response)
                async for line in response.aiter_lines():
                    if not line.strip():
                        continue
                    event = json.loads(line)
                    if event.get("error"):
                        raise LLMError(f"Ollama reported an error: {event['error']}")
                    if text := event.get("message", {}).get("content"):
                        yield text
                    if event.get("done"):
                        return
        except (httpx.HTTPError, json.JSONDecodeError) as error:
            raise self._unreachable(error) from error

    async def complete(self, messages: list[Message], options: GenerationOptions) -> str:
        try:
            response = await self._client.post(
                f"{self._base_url}/api/chat",
                json=self._body(messages, options, stream=False),
                timeout=_timeout(options),
            )
            if response.status_code != 200:
                raise self._error(response)
            return str(response.json()["message"]["content"])
        except (httpx.HTTPError, ValueError, KeyError) as error:
            raise self._unreachable(error) from error

    async def check(self) -> ProviderStatus:
        try:
            response = await self._client.get(f"{self._base_url}/api/tags", timeout=5)
            response.raise_for_status()
            models = sorted(item["name"] for item in response.json().get("models", []))
        except (httpx.HTTPError, ValueError, KeyError, TypeError) as error:
            return ProviderStatus(False, message=self._unreachable(error).message)
        available = self.model in models or f"{self.model}:latest" in models
        message = None if available else self._missing_model()
        return ProviderStatus(True, available, models, message)

    def _body(
        self, messages: list[Message], options: GenerationOptions, *, stream: bool
    ) -> dict[str, Any]:
        body: dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "stream": stream,
            "options": {
                "temperature": options.temperature,
                "num_predict": options.max_tokens,
                "num_ctx": options.context_window,
            },
        }
        if options.json_schema:
            body["format"] = options.json_schema
        return body

    def _missing_model(self) -> str:
        if not self.model:
            return "No model is selected."
        return f"The model '{self.model}' is not installed. Run: ollama pull {self.model}"

    def _error(self, response: httpx.Response) -> LLMError:
        if response.status_code == 404:
            return LLMError(self._missing_model())
        return LLMError(f"Ollama answered with HTTP {response.status_code}.")

    def _unreachable(self, error: Exception) -> LLMError:
        if isinstance(error, httpx.ConnectError):
            return LLMError(f"Ollama is not running at {self._base_url}. Start it: ollama serve")
        if isinstance(error, httpx.TimeoutException):
            return LLMError("Ollama took too long to answer. Raise the timeout in Settings.")
        return LLMError("The answer from Ollama could not be read.", details=type(error).__name__)


def _timeout(options: GenerationOptions) -> httpx.Timeout:
    return httpx.Timeout(options.timeout_seconds, connect=5)
