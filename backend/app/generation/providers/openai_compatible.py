"""Provider for any server that implements the OpenAI chat completions API
(vLLM, llama.cpp, LM Studio, OpenAI and others)."""

from __future__ import annotations

import json
from collections.abc import AsyncIterator
from typing import Any

import httpx

from app.core.errors import LLMError
from app.generation.providers.base import GenerationOptions, Message, ProviderStatus


class OpenAICompatibleProvider:
    name = "openai"

    def __init__(
        self, client: httpx.AsyncClient, base_url: str, model: str, api_key: str | None
    ) -> None:
        self._client = client
        self._base_url = base_url
        self.model = model
        self._headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
        # Some newer hosted models only accept this name; learned from the first rejection.
        self._limit_field = "max_tokens"

    async def stream(
        self, messages: list[Message], options: GenerationOptions
    ) -> AsyncIterator[str]:
        try:
            for attempt in range(2):
                async with self._client.stream(
                    "POST",
                    f"{self._base_url}/chat/completions",
                    json=self._body(messages, options, stream=True),
                    headers=self._headers,
                    timeout=_timeout(options),
                ) as response:
                    if response.status_code != 200:
                        await response.aread()
                        if attempt == 0 and self._switch_limit_field(response):
                            continue
                        raise self._error(response)
                    async for line in response.aiter_lines():
                        if not line.startswith("data:"):
                            continue
                        payload = line[5:].strip()
                        if payload == "[DONE]":
                            return
                        event = json.loads(payload)
                        if event.get("error"):
                            raise LLMError("The LLM server reported an error while answering.")
                        for choice in event.get("choices", []):
                            if text := (choice.get("delta") or {}).get("content"):
                                yield text
                    return
        except (httpx.HTTPError, json.JSONDecodeError) as error:
            raise self._unreachable(error) from error

    async def complete(self, messages: list[Message], options: GenerationOptions) -> str:
        try:
            for attempt in range(2):
                response = await self._client.post(
                    f"{self._base_url}/chat/completions",
                    json=self._body(messages, options, stream=False),
                    headers=self._headers,
                    timeout=_timeout(options),
                )
                if response.status_code == 200:
                    return str(response.json()["choices"][0]["message"]["content"] or "")
                if attempt == 1 or not self._switch_limit_field(response):
                    raise self._error(response)
        except (httpx.HTTPError, ValueError, KeyError, IndexError) as error:
            raise self._unreachable(error) from error
        raise AssertionError("unreachable")

    async def check(self) -> ProviderStatus:
        try:
            response = await self._client.get(
                f"{self._base_url}/models", headers=self._headers, timeout=5
            )
            if response.status_code != 200:
                return ProviderStatus(False, message=self._error(response).message)
            models = sorted(item["id"] for item in response.json().get("data", []))
        except (httpx.HTTPError, ValueError, KeyError, TypeError) as error:
            return ProviderStatus(False, message=self._unreachable(error).message)
        available = self.model in models
        message = None if available else f"The server does not list a model named '{self.model}'."
        return ProviderStatus(True, available, models, message)

    def _body(
        self, messages: list[Message], options: GenerationOptions, *, stream: bool
    ) -> dict[str, Any]:
        # The context window is fixed by the server here; it only limits our prompt size.
        return {
            "model": self.model,
            "messages": messages,
            "temperature": options.temperature,
            self._limit_field: options.max_tokens,
            "stream": stream,
        }

    def _switch_limit_field(self, response: httpx.Response) -> bool:
        if response.status_code == 400 and "max_completion_tokens" in response.text:
            self._limit_field = "max_completion_tokens"
            return True
        return False

    def _error(self, response: httpx.Response) -> LLMError:
        # The body is not passed on: some servers echo request headers or keys in it.
        messages = {
            401: "The LLM server rejected the API key.",
            403: "The LLM server refused access. Check the API key.",
            404: f"The LLM server has no model '{self.model}', or the endpoint is wrong. "
            "The address usually ends in /v1.",
            429: "The LLM server is rate limiting requests. Try again shortly.",
        }
        fallback = f"The LLM server answered with HTTP {response.status_code}."
        return LLMError(messages.get(response.status_code, fallback))

    def _unreachable(self, error: Exception) -> LLMError:
        if isinstance(error, httpx.ConnectError):
            return LLMError(f"No LLM server is reachable at {self._base_url}.")
        if isinstance(error, httpx.TimeoutException):
            return LLMError("The LLM server took too long. Raise the timeout in Settings.")
        return LLMError(
            "The answer from the LLM server could not be read.", details=type(error).__name__
        )


def _timeout(options: GenerationOptions) -> httpx.Timeout:
    return httpx.Timeout(options.timeout_seconds, connect=10)
