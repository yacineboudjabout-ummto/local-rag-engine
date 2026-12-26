"""Retrieval, chat, settings and system endpoints."""

import json
import logging
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient

from app.core.logging import redact
from tests.conftest import FakeLLM, example, upload, use_llm, wait_for

QUESTION = "When does the gateway return GW-504?"


def parse_events(body: str) -> list[dict[str, Any]]:
    events = []
    for block in body.strip().split("\n\n"):
        name, data = block.split("\n", 1)
        event = json.loads(data.removeprefix("data: "))
        assert name == f"event: {event['type']}"
        events.append(event)
    return events


@pytest.fixture
def library(client: TestClient) -> TestClient:
    upload(client, example("gateway-operations.md"), example("security-policy.pdf"))
    return client


# --------------------------------------------------------------- retrieval


def test_search_returns_scores_metadata_and_timings(library: TestClient) -> None:
    body = {"query": QUESTION, "strategy": "hybrid_rerank", "params": {"final_top_k": 3}}
    result = library.post("/api/retrieval/search", json=body).json()
    top = result["hits"][0]
    assert top["filename"] == "gateway-operations.md"
    assert "GW-504" in top["text"]
    assert top["scores"]["bm25_rank"] == 1 and top["scores"]["rerank_score"] == top["score"]
    assert len(result["hits"]) == 3
    assert result["total_ms"] >= sum(result["timings_ms"].values()) * 0.99


def test_compare_runs_every_strategy(library: TestClient) -> None:
    results = library.post("/api/retrieval/compare", json={"query": QUESTION}).json()["results"]
    assert set(results) == {"dense", "bm25", "hybrid", "hybrid_rerank"}
    assert all(r["hits"] for r in results.values())


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"query": ""},
        {"query": "   "},
        {"query": "x" * 2001},
        {"query": "x", "strategy": "magic"},
        {"query": "x", "params": {"final_top_k": 0}},
        {"query": "x", "params": {"dense_weight": 0, "bm25_weight": 0}},
        {"query": "x", "unknown": 1},
    ],
)
def test_search_validation(client: TestClient, body: dict[str, Any]) -> None:
    response = client.post("/api/retrieval/search", json=body)
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"


def test_search_in_an_empty_library(client: TestClient) -> None:
    result = client.post("/api/retrieval/search", json={"query": "anything"}).json()
    assert (result["hits"], result["index_size"]) == ([], 0)


# -------------------------------------------------------------------- chat


@pytest.mark.parametrize("provider", ["ollama", "openai"])
def test_streamed_answer(library: TestClient, llm: FakeLLM, provider: str) -> None:
    use_llm(library, provider)
    llm.reply = lambda messages: "After 30 seconds [Source 1, Page 77]. Made up [Source 42]."
    body = {"question": QUESTION, "stream": True}
    with library.stream("POST", "/api/chat", json=body) as response:
        assert response.headers["content-type"].startswith("text/event-stream")
        events = parse_events(response.read().decode())

    stages = [e["stage"] for e in events if e["type"] == "stage"]
    assert stages == ["dense", "bm25", "fused", "reranked"]
    events = events[len(stages) :]  # all of them come before the sources
    assert [events[0]["type"], events[-1]["type"]] == ["sources", "done"]
    tokens = [e["text"] for e in events if e["type"] == "token"]
    assert len(tokens) > 3
    done = events[-1]
    assert "".join(tokens) == done["answer"] == "After 30 seconds [Source 1]. Made up."
    assert (done["cited_sources"], done["removed_citations"]) == ([1], 1)
    cited = events[0]["sources"][0]
    stored = library.get(f"/api/documents/{cited['hit']['document_id']}/chunks").json()["items"]
    assert cited["hit"]["text"] in [c["text"] for c in stored]


def test_get_stream_endpoint(library: TestClient, llm: FakeLLM) -> None:
    use_llm(library)
    llm.reply = lambda messages: "Fine [Source 1]."
    params = {"question": QUESTION, "strategy": "bm25"}
    events = parse_events(library.get("/api/chat/stream", params=params).text)
    assert [e["stage"] for e in events if e["type"] == "stage"] == ["bm25"]
    assert next(e for e in events if e["type"] == "sources")["strategy"] == "bm25"
    assert events[-1]["answer"].startswith("Fine [Source 1")


def test_json_answer_and_pdf_page_citation(library: TestClient, llm: FakeLLM) -> None:
    use_llm(library, stream=False)
    llm.reply = lambda messages: "Every 90 days [Source 1]."
    body = {"question": "How often are master keys rotated?"}
    answer = library.post("/api/chat", json=body).json()
    page = answer["sources"][0]["hit"]["page_number"]
    assert answer["sources"][0]["hit"]["filename"] == "security-policy.pdf"
    assert answer["answer"] == f"Every 90 days [Source 1, Page {page}]."


def test_the_prompt_contains_the_passages_and_history(library: TestClient, llm: FakeLLM) -> None:
    use_llm(library)
    history = [{"role": "user", "content": "Hi"}, {"role": "assistant", "content": "Hello"}]
    library.post("/api/chat", json={"question": QUESTION, "history": history})
    messages = json.loads(llm.requests[-1].content)["messages"]
    assert [m["role"] for m in messages] == ["system", "user", "assistant", "user"]
    assert "abandons the call and returns GW-504" in messages[-1]["content"]


def test_without_matching_passages_the_model_is_not_asked(client: TestClient, llm: FakeLLM) -> None:
    use_llm(client)
    answer = client.post("/api/chat", json={"question": "Anything?"}).json()
    assert answer["insufficient_context"] is True
    assert answer["sources"] == []
    assert llm.requests == []


def test_off_topic_questions_are_declined_without_asking_the_model(
    library: TestClient, llm: FakeLLM
) -> None:
    use_llm(library)
    llm.reply = lambda messages: "France won [Source 1]."
    body = {"question": "Who won the football world cup in 1998?"}
    answer = library.post("/api/chat", json=body).json()
    assert (answer["insufficient_context"], answer["cited_sources"]) == (True, [])
    assert answer["sources"]  # the closest passages are still shown
    assert llm.requests == []
    use_llm(library, min_relevance=-100)
    assert library.post("/api/chat", json=body).json()["insufficient_context"] is False


def test_chat_needs_an_llm(library: TestClient) -> None:
    for body in ({"question": "x"}, {"question": "x", "stream": True}):
        response = library.post("/api/chat", json=body)
        assert response.status_code == 409
        assert response.json()["error"]["code"] == "llm_not_configured"


def test_llm_failures(library: TestClient, llm: FakeLLM) -> None:
    use_llm(library)
    llm.failure = httpx.ConnectError("refused")
    response = library.post("/api/chat", json={"question": QUESTION})
    assert response.status_code == 502
    assert "ollama serve" in response.json()["error"]["message"]
    body = {"question": QUESTION, "stream": True}
    events = parse_events(library.post("/api/chat", json=body).text)
    assert [e["type"] for e in events if e["type"] != "stage"] == ["sources", "error"]


# ---------------------------------------------------------------- settings


def test_settings_persist(make_client: Callable[[], TestClient]) -> None:
    first = make_client()
    change = {"retrieval": {"strategy": "bm25", "final_top_k": 7}}
    updated = first.put("/api/settings", json=change).json()
    assert updated["retrieval"]["strategy"] == "bm25"
    first.__exit__(None, None, None)
    assert make_client().get("/api/settings").json() == updated


def test_api_key_is_write_only(
    client: TestClient, llm: FakeLLM, caplog: pytest.LogCaptureFixture
) -> None:
    secret = "sk-very-secret-value-123"
    with caplog.at_level(logging.DEBUG):
        use_llm(client, "openai")
        response = client.put("/api/settings", json={"llm_api_key": secret})
        assert response.json()["llm_api_key_set"] is True
        client.post("/api/settings/llm/check")
    assert llm.requests[-1].headers["Authorization"] == f"Bearer {secret}"
    everything = response.text + client.get("/api/settings").text + client.get("/api/stats").text
    assert secret not in everything + caplog.text


def test_api_key_does_not_follow_to_another_server(client: TestClient, llm: FakeLLM) -> None:
    use_llm(client, "openai")
    client.put("/api/settings", json={"llm_api_key": "sk-secret-123456"})
    use_llm(client, "openai", temperature=0.5)
    assert client.get("/api/settings").json()["llm_api_key_set"] is True
    use_llm(client, "openai", base_url="http://other.test/v1")
    assert client.get("/api/settings").json()["llm_api_key_set"] is False
    client.post("/api/settings/llm/check")
    assert "Authorization" not in llm.requests[-1].headers


@pytest.mark.parametrize(
    "change",
    [
        {"chunking": {"chunk_size": 100, "chunk_overlap": 80}},
        {"llm": {"provider": "ollama", "base_url": "file:///etc/passwd"}},
        {"llm": {"provider": "ollama", "base_url": "http://user:pw@host"}},
        {"llm": {"max_tokens": 5000, "context_window": 4096}},
        {"evaluation": {"k_values": [0]}},
        {"unknown": {}},
    ],
)
def test_invalid_settings_are_rejected(client: TestClient, change: dict[str, Any]) -> None:
    before = client.get("/api/settings").json()
    assert client.put("/api/settings", json=change).status_code == 422
    assert client.get("/api/settings").json() == before


def test_validation_errors_do_not_echo_the_key(client: TestClient) -> None:
    response = client.put("/api/settings", json={"llm_api_key": {"oops": "sk-secret-123456"}})
    assert response.status_code == 422
    assert "sk-secret" not in response.text


def test_llm_check(client: TestClient, llm: FakeLLM) -> None:
    assert client.post("/api/settings/llm/check").json()["configured"] is False
    use_llm(client)
    status = client.post("/api/settings/llm/check").json()
    assert (status["reachable"], status["model_available"]) == (True, True)
    use_llm(client, model="")
    status = client.post("/api/settings/llm/check").json()
    assert (status["configured"], status["models"]) == (False, ["test-model:latest"])


def test_a_language_model_server_can_be_tried_before_saving(
    client: TestClient, llm: FakeLLM
) -> None:
    llm.models = ["b:1b", "a:3b"]
    body = {"provider": "ollama", "base_url": "http://llm.test"}
    found = client.post("/api/settings/llm/check", json=body).json()
    assert (found["reachable"], found["models"]) == (True, ["a:3b", "b:1b"])
    assert client.get("/api/settings").json()["llm"]["provider"] == "none"


def test_a_saved_key_is_not_sent_to_a_server_that_is_only_tried(
    client: TestClient, llm: FakeLLM
) -> None:
    use_llm(client, "openai")
    client.put("/api/settings", json={"llm_api_key": "sk-saved-secret"})
    other = {"provider": "openai", "base_url": "http://elsewhere.test/v1"}
    client.post("/api/settings/llm/check", json=other)
    assert "authorization" not in llm.requests[-1].headers
    client.post("/api/settings/llm/check")
    assert llm.requests[-1].headers["authorization"] == "Bearer sk-saved-secret"


def test_search_models_tell_whether_they_are_on_this_computer(client: TestClient) -> None:
    models = {m["role"]: m for m in client.get("/api/models").json()}
    assert models["embedding"]["name"] == "BAAI/bge-small-en-v1.5"
    assert models["embedding"]["cached"] and models["reranker"]["cached"]
    client.put("/api/settings", json={"reranker": {"model": "nobody/not-there"}})
    models = {m["role"]: m for m in client.get("/api/models").json()}
    assert models["reranker"] == {
        "role": "reranker",
        "name": "nobody/not-there",
        "cached": False,
        "loaded": False,
    }


def test_changed_chunking_is_remembered_until_the_library_is_rebuilt(library: TestClient) -> None:
    def state() -> tuple[bool, list[str], int]:
        body = library.get("/api/settings").json()
        return body["index_stale"], body["stale_reasons"], body["stale_documents"]

    assert state() == (False, [], 0)
    chunking = {"chunk_size": 120, "chunk_overlap": 20}
    library.put("/api/settings", json={"chunking": chunking})
    assert state() == (True, ["chunking"], 2)
    first = library.get("/api/documents").json()[0]["id"]
    library.post(f"/api/documents/{first}/reindex")
    wait_for(lambda: library.get(f"/api/documents/{first}").json()["status"] == "ready")
    assert state() == (True, ["chunking"], 1)
    library.post("/api/index/rebuild")
    wait_for(lambda: all(d["status"] == "ready" for d in library.get("/api/documents").json()))
    assert state() == (False, [], 0)


def test_changing_the_embedding_model_marks_the_index_stale(library: TestClient) -> None:
    change = {"embedding": {"model": "some/other-model"}}
    settings = library.put("/api/settings", json=change).json()
    assert settings["index_stale"] is True
    # Searches keep using the model the index was built with.
    result = library.post("/api/retrieval/search", json={"query": QUESTION}).json()
    assert result["hits"]


# ------------------------------------------------------------------ system


def test_the_server_starts_without_loading_pytorch() -> None:
    """Loading it takes about half of the start-up time, so it happens in the background."""
    code = "import sys, app.main; sys.exit('torch' in sys.modules)"
    subprocess.run([sys.executable, "-c", code], check=True, cwd=Path(__file__).parents[1])


def test_health_and_stats(library: TestClient) -> None:
    health = library.get("/api/health").json()
    assert (health["status"], health["device"]) == ("ok", "cpu")
    library.post("/api/retrieval/search", json={"query": "keys"})
    stats = library.get("/api/stats").json()
    assert (stats["documents"], stats["queries"]["searches"]) == (2, 1)
    assert stats["chunks"] == health["indexed_chunks"]
    assert stats["latest_benchmark"] is None and stats["latest_evaluation"] is None


def test_errors_have_one_shape(client: TestClient) -> None:
    for method, path, status in (
        ("GET", "/api/nothing", 404),
        ("DELETE", "/api/health", 405),
        ("GET", "/api/documents/unknown", 404),
        ("GET", "/api/benchmark/results/unknown", 404),
    ):
        response = client.request(method, path)
        assert response.status_code == status
        assert set(response.json()["error"]) == {"code", "message", "details"}


def test_large_json_bodies_are_rejected(client: TestClient) -> None:
    response = client.post("/api/retrieval/search", content=b"x" * (3 * 1024 * 1024))
    assert response.status_code == 413


def test_foreign_hosts_and_origins_are_refused(client: TestClient) -> None:
    assert client.get("/api/health", headers={"Host": "evil.example"}).status_code == 400
    allowed = client.get("/api/health", headers={"Origin": "http://localhost:3000"})
    assert allowed.headers["access-control-allow-origin"] == "http://localhost:3000"
    denied = client.get("/api/health", headers={"Origin": "http://evil.example"})
    assert "access-control-allow-origin" not in denied.headers


def test_api_documentation(client: TestClient) -> None:
    paths = client.get("/openapi.json").json()["paths"]
    for path in (
        "/api/documents/upload", "/api/documents", "/api/documents/{document_id}",
        "/api/documents/{document_id}/reindex", "/api/retrieval/search", "/api/chat",
        "/api/chat/stream", "/api/evaluation/run", "/api/evaluation/results",
        "/api/evaluation/results/{run_id}", "/api/benchmark/run", "/api/benchmark/results",
        "/api/benchmark/results/{run_id}", "/api/settings", "/api/health",
    ):  # fmt: skip
        assert path in paths


def test_log_redaction() -> None:
    line = redact("Authorization: Bearer abc.def-123456 api_key='topsecret' sk-abcdefgh1234")
    assert "abc.def" not in line and "topsecret" not in line and "sk-abc" not in line
