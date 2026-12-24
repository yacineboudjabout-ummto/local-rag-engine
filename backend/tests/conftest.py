"""Shared fixtures. Retrieval runs on the real embedding and reranking models; only the LLM
server is replaced, by an in-process HTTP transport."""

from __future__ import annotations

import json
import time
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import httpx
import pymupdf
import pytest
from fastapi.testclient import TestClient

from app.core.config import AppConfig
from app.core.container import Container
from app.core.model_registry import ModelRegistry
from app.main import create_app

REPO = Path(__file__).resolve().parents[2]
EXAMPLES = REPO / "examples"


@pytest.fixture(scope="session")
def models() -> ModelRegistry:
    return ModelRegistry("cpu")


@pytest.fixture
def config(tmp_path: Path) -> AppConfig:
    return AppConfig(
        _env_file=None,
        data_dir=tmp_path / "data",
        examples_dir=EXAMPLES,
        allowed_hosts=["testserver"],
        max_upload_mb=1,
        max_files_per_upload=5,
        log_level="WARNING",
    )


class FakeLLM:
    """Speaks the Ollama and OpenAI wire formats. ``reply`` decides what it says."""

    def __init__(self) -> None:
        self.reply: Callable[[list[dict[str, str]]], str] = lambda messages: "ok"
        self.requests: list[httpx.Request] = []
        self.models = ["test-model:latest"]
        self.failure: Exception | None = None
        self.status = 200

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        if self.failure is not None:
            raise self.failure
        if self.status != 200:
            return httpx.Response(self.status, json={"error": "secret sk-leaked123456"})
        path = request.url.path
        if path == "/api/tags":
            return httpx.Response(200, json={"models": [{"name": name} for name in self.models]})
        if path.endswith("/models"):
            return httpx.Response(200, json={"data": [{"id": name} for name in self.models]})
        body = json.loads(request.content)
        text = self.reply(body["messages"])
        # Split in awkward places on purpose: citations must survive being cut in half.
        pieces = [text[i : i + 3] for i in range(0, len(text), 3)]
        if path == "/api/chat":
            if not body["stream"]:
                return httpx.Response(200, json={"message": {"content": text}, "done": True})
            lines = [json.dumps({"message": {"content": p}, "done": False}) for p in pieces]
            lines.append(json.dumps({"message": {"content": ""}, "done": True}))
            return httpx.Response(200, text="\n".join(lines) + "\n")
        if not body["stream"]:
            return httpx.Response(200, json={"choices": [{"message": {"content": text}}]})
        events = [json.dumps({"choices": [{"delta": {"content": p}}]}) for p in pieces]
        return httpx.Response(200, text="".join(f"data: {e}\n\n" for e in [*events, "[DONE]"]))


@pytest.fixture
def llm() -> FakeLLM:
    return FakeLLM()


@pytest.fixture
def make_client(
    config: AppConfig, models: ModelRegistry, llm: FakeLLM
) -> Iterator[Callable[[], TestClient]]:
    """Each call starts the application anew on the same data directory, like a restart."""
    opened: list[TestClient] = []

    def factory(settings: AppConfig) -> Container:
        http = httpx.AsyncClient(transport=httpx.MockTransport(llm))
        return Container(settings, http=http, models=models)

    def start() -> TestClient:
        client = TestClient(create_app(config, factory), raise_server_exceptions=False)
        client.__enter__()
        opened.append(client)
        return client

    yield start
    for client in opened:
        client.__exit__(None, None, None)


@pytest.fixture
def client(make_client: Callable[[], TestClient]) -> TestClient:
    return make_client()


def wait_for(condition: Callable[[], Any], timeout: float = 60) -> Any:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if result := condition():
            return result
        time.sleep(0.05)
    raise AssertionError("timed out")


def upload(client: TestClient, *files: tuple[str, bytes]) -> list[dict[str, Any]]:
    """Upload and wait until every accepted document has been processed."""
    response = client.post("/api/documents/upload", files=[("files", file) for file in files])
    assert response.status_code == 202, response.text
    ids = [document["id"] for document in response.json()["accepted"]]

    def settled() -> list[dict[str, Any]] | None:
        documents = [client.get(f"/api/documents/{i}").json() for i in ids]
        return documents if all(d["status"] in {"ready", "failed"} for d in documents) else None

    result: list[dict[str, Any]] = wait_for(settled)
    return result


def example(name: str) -> tuple[str, bytes]:
    return name, (EXAMPLES / "documents" / name).read_bytes()


def use_llm(client: TestClient, provider: str = "ollama", **extra: Any) -> None:
    base_url = "http://llm.test/v1" if provider == "openai" else "http://llm.test"
    llm_settings = {"provider": provider, "model": "test-model", "base_url": base_url, **extra}
    response = client.put("/api/settings", json={"llm": llm_settings})
    assert response.status_code == 200, response.text


def make_pdf(path: Path, pages: list[list[tuple[float, str, float]]], **save: Any) -> Path:
    """Each page is a list of (y position, text, font size)."""
    document = pymupdf.open()
    for lines in pages:
        page = document.new_page()
        for y, text, size in lines:
            page.insert_text((60, y), text, fontsize=size)
    document.save(path, **save)
    return path
