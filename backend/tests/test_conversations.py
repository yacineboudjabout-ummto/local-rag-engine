"""Conversations are kept only by choice, and deleting them removes the text from the disk."""

from __future__ import annotations

import json
from collections.abc import Callable
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.core.config import AppConfig
from app.models.chat import ChatRequest
from tests.conftest import FakeLLM, example, upload, use_llm

QUESTION = "How long must a password be, zebrafish?"  # an unusual word to look for on the disk


@pytest.fixture
def library(client: TestClient, llm: FakeLLM) -> TestClient:
    upload(client, example("security-policy.pdf"))
    use_llm(client)
    llm.reply = lambda messages: "At least 14 characters [Source 1]."
    return client


def keep(client: TestClient, value: bool = True) -> None:
    body = {"privacy": {"store_conversations": value}}
    assert client.put("/api/settings", json=body).status_code == 200


def start(client: TestClient) -> str:
    response = client.post("/api/conversations", json={})
    assert response.status_code == 201, response.text
    conversation_id: str = response.json()["id"]
    return conversation_id


def ask(client: TestClient, question: str = QUESTION, **body: Any) -> list[dict[str, Any]]:
    response = client.post("/api/chat", json={"question": question, "stream": True, **body})
    assert response.status_code == 200, response.text
    blocks = response.text.strip().split("\n\n")
    return [json.loads(block.split("data: ", 1)[1]) for block in blocks]


def test_nothing_is_kept_before_the_user_has_chosen(library: TestClient, config: AppConfig) -> None:
    assert library.get("/api/settings").json()["privacy"]["store_conversations"] is None
    assert library.post("/api/conversations", json={}).status_code == 409
    ask(library)
    assert library.get("/api/conversations").json() == []
    assert b"zebrafish" not in (config.data_dir / "rag.db").read_bytes()


def test_a_conversation_survives_a_restart(
    library: TestClient, make_client: Callable[[], TestClient]
) -> None:
    keep(library)
    conversation = start(library)
    events = ask(library, conversation_id=conversation)
    again = make_client()
    (listed,) = again.get("/api/conversations").json()
    assert (listed["id"], listed["title"], listed["questions"]) == (conversation, QUESTION, 1)
    (exchange,) = again.get(f"/api/conversations/{conversation}").json()["exchanges"]
    assert exchange["question"] == QUESTION
    assert exchange["answer"] == "At least 14 characters [Source 1, Page 1]."
    assert exchange["status"] == "done"
    assert exchange["cited_sources"] == [1]
    # The passage is kept as it was shown, with the place in the original.
    sources = next(e for e in events if e["type"] == "sources")["sources"]
    assert exchange["sources"] == sources
    assert exchange["sources"][0]["hit"]["positions"]["page"] == 1


def test_a_question_without_a_conversation_stays_private(library: TestClient) -> None:
    keep(library)
    ask(library)
    assert library.get("/api/conversations").json() == []


def test_the_history_comes_from_the_conversation(library: TestClient, llm: FakeLLM) -> None:
    keep(library)
    conversation = start(library)
    ask(library, conversation_id=conversation)
    ask(library, "Which passwords are rejected by the policy?", conversation_id=conversation)
    messages = json.loads(llm.requests[-1].content)["messages"]
    assert [m["content"] for m in messages[1:-1]] == [QUESTION, "At least 14 characters."]


def test_editing_a_question_replaces_what_came_after(library: TestClient) -> None:
    keep(library)
    conversation = start(library)
    for question in ("First password question?", "Second password question?", "Third password?"):
        ask(library, question, conversation_id=conversation)
    exchanges = library.get(f"/api/conversations/{conversation}").json()["exchanges"]
    body = {"conversation_id": conversation, "replace_from": exchanges[1]["id"]}
    ask(library, "Edited password question?", **body)
    now = library.get(f"/api/conversations/{conversation}").json()["exchanges"]
    assert [e["question"] for e in now] == ["First password question?", "Edited password question?"]


def test_the_client_can_name_an_exchange(library: TestClient) -> None:
    keep(library)
    conversation = start(library)
    first, second = "a" * 32, "b" * 32
    ask(library, conversation_id=conversation, exchange_id=first)
    ask(library, "Edited?", conversation_id=conversation, exchange_id=second, replace_from=first)
    (exchange,) = library.get(f"/api/conversations/{conversation}").json()["exchanges"]
    assert exchange["id"] == second
    taken = {"question": "Again?", "conversation_id": conversation, "exchange_id": second}
    assert library.post("/api/chat", json=taken).status_code == 409


def test_failed_answers_are_kept_as_such(library: TestClient, llm: FakeLLM) -> None:
    keep(library)
    conversation = start(library)
    llm.status = 500
    ask(library, conversation_id=conversation)
    (exchange,) = library.get(f"/api/conversations/{conversation}").json()["exchanges"]
    assert exchange["status"] == "error" and "500" in exchange["error"]["message"]


def test_leaving_during_an_answer_keeps_what_had_arrived(library: TestClient) -> None:
    keep(library)
    conversation = start(library)
    chat = library.app.state.container.chat  # type: ignore[attr-defined]

    async def leave_early() -> None:
        events = await chat.open(ChatRequest(question=QUESTION, conversation_id=conversation))
        async for event in events:
            if event.type == "token":
                break
        await events.aclose()

    assert library.portal is not None
    library.portal.call(leave_early)
    (exchange,) = library.get(f"/api/conversations/{conversation}").json()["exchanges"]
    assert exchange["status"] == "stopped"
    assert exchange["answer"] == "At"
    assert exchange["sources"]


def test_rename_and_search(library: TestClient) -> None:
    keep(library)
    first, second = start(library), start(library)
    ask(library, conversation_id=first)
    ask(library, "Combien de caractères ? Équipe", conversation_id=second)
    path = f"/api/conversations/{first}"
    assert library.patch(path, json={"title": "  Passwords  "}).json()["title"] == "Passwords"
    assert library.patch(path, json={"title": " "}).status_code == 422

    def found(query: str) -> list[str]:
        response = library.get("/api/conversations", params={"query": query})
        return [c["id"] for c in response.json()]

    assert found("PASSWORDS") == [first]
    assert found("équipe") == [second]
    assert set(found("14 characters")) == {first, second}  # answers are searched too
    assert found("100%") == []


def test_export_lists_the_sources(library: TestClient) -> None:
    keep(library)
    conversation = start(library)
    ask(library, conversation_id=conversation)
    response = library.get(f"/api/conversations/{conversation}/export")
    assert response.headers["content-type"].startswith("text/markdown")
    assert "attachment" in response.headers["content-disposition"]
    assert f"## {QUESTION}" in response.text
    assert "At least 14 characters [1]." in response.text
    place = "1. security-policy.pdf, page 1, Information Security Policy > Passwords"
    assert place in response.text
    assert "> Passwords must have at least 14 characters." in response.text


def on_disk(config: AppConfig) -> bytes:
    return b"".join(path.read_bytes() for path in config.data_dir.glob("rag.db*"))


def test_deleting_removes_the_text_from_the_disk(library: TestClient, config: AppConfig) -> None:
    keep(library)
    first, second = start(library), start(library)
    ask(library, conversation_id=first)
    ask(library, "Another password question, axolotl?", conversation_id=second)
    assert b"zebrafish" in on_disk(config) and b"axolotl" in on_disk(config)
    assert library.delete(f"/api/conversations/{first}").status_code == 204
    assert b"zebrafish" not in on_disk(config)
    assert b"axolotl" in on_disk(config)
    assert library.delete("/api/conversations").json() == {"conversations": 1, "backups": 0}
    assert b"axolotl" not in on_disk(config)


def test_deleting_everything_includes_backups_with_conversations(
    library: TestClient, config: AppConfig
) -> None:
    keep(library)
    ask(library, conversation_id=start(library))
    backups = config.data_dir / "backups"
    backups.mkdir()
    (backups / "with.db").write_bytes(b"")
    library.app.state.container.database.back_up(backups / "with.db")  # type: ignore[attr-defined]
    (backups / "unrelated.txt").write_text("stays")
    assert library.delete("/api/conversations").json() == {"conversations": 1, "backups": 1}
    assert [path.name for path in backups.iterdir()] == ["unrelated.txt"]


def test_unknown_conversations(library: TestClient) -> None:
    keep(library)
    assert library.get("/api/conversations/nope").status_code == 404
    body = {"question": "Hi there?", "conversation_id": "nope", "stream": True}
    assert library.post("/api/chat", json=body).status_code == 404


def test_follow_ups_are_searched_in_full(library: TestClient, llm: FakeLLM) -> None:
    def reply(messages: list[dict[str, str]]) -> str:
        if "rewrite the last question" in messages[0]["content"]:
            return "How long must a password be?"
        return "14 characters [Source 1]."

    llm.reply = reply
    history = [
        {"role": "user", "content": "Tell me about passwords."},
        {"role": "assistant", "content": "They follow the policy."},
    ]
    events = ask(library, "and how long?", history=history)
    query = next(e for e in events if e["type"] == "query")
    assert query == {
        "type": "query",
        "original": "and how long?",
        "query": "How long must a password be?",
        "duration_ms": query["duration_ms"],
    }
    prompt = json.loads(llm.requests[-1].content)["messages"][-1]["content"]
    assert "Question: How long must a password be?" in prompt
    assert "at least 14 characters" in prompt


def test_rewriting_can_be_turned_off(library: TestClient, llm: FakeLLM) -> None:
    use_llm(library, rewrite_follow_ups=False)
    history = [{"role": "user", "content": "a?"}, {"role": "assistant", "content": "b"}]
    before = len(llm.requests)
    events = ask(library, "and how long is a password?", history=history)
    assert not [e for e in events if e["type"] == "query"]
    assert len(llm.requests) == before + 1


def test_stages_arrive_as_they_finish(library: TestClient) -> None:
    events = ask(library)
    kinds = [(e["type"], e.get("stage")) for e in events[:5]]
    assert kinds == [
        ("stage", "dense"),
        ("stage", "bm25"),
        ("stage", "fused"),
        ("stage", "reranked"),
        ("sources", None),
    ]
    times = [e["elapsed_ms"] for e in events[:4]]
    assert times == sorted(times) and times[0] > 0
    reranked, sources = events[3]["ranking"], events[4]["sources"]
    assert [item["key"] for item in reranked][: len(sources)] == [s["hit"]["key"] for s in sources]
    assert {i["key"] for i in reranked} <= {i["key"] for i in events[2]["ranking"]}


def test_a_search_can_be_followed_live(library: TestClient) -> None:
    body = {"query": "password length", "strategy": "hybrid"}
    response = library.post("/api/retrieval/stream", json=body)
    blocks = response.text.strip().split("\n\n")
    events = [json.loads(block.split("data: ", 1)[1]) for block in blocks]
    assert [e.get("stage", e["type"]) for e in events] == ["dense", "bm25", "fused", "result"]
    direct = library.post("/api/retrieval/search", json=body).json()
    ids = [hit["chunk_id"] for hit in direct["hits"]]
    assert [hit["chunk_id"] for hit in events[-1]["response"]["hits"]] == ids


def test_a_question_can_go_to_another_model(library: TestClient, llm: FakeLLM) -> None:
    events = ask(library, model="other-model")
    assert json.loads(llm.requests[-1].content)["model"] == "other-model"
    assert events[-1]["model"] == "other-model"
    ask(library)
    assert json.loads(llm.requests[-1].content)["model"] == "test-model"  # for one question only
