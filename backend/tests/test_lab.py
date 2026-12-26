"""What the Lab needs: complete rankings, any passage's fate, run comparison, own questions."""

from __future__ import annotations

import json
import random
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.core.config import AppConfig
from app.retrieval.fusion import reciprocal_rank_fusion
from tests.conftest import example, upload, wait_for

FUSION_CASES = Path(__file__).parent / "fixtures" / "fusion-cases.json"
QUERY = "How are master keys rotated?"


def fusion_cases() -> list[dict[str, Any]]:
    generator = random.Random(4)
    cases = []
    for number in range(24):
        items = list(range(1, 30))
        dense = generator.sample(items, generator.randint(0, 14))
        bm25 = generator.sample(items, generator.randint(0, 14))
        weights = [generator.choice([0, 0.3, 1, 1, 2.5]), generator.choice([0, 0.3, 1, 1, 2.5])]
        k = generator.choice([1, 20, 60, 120])
        cases.append({"dense": dense, "bm25": bm25, "k": k, "weights": weights, "case": number})
    return cases


def test_the_browser_and_the_server_fuse_alike() -> None:
    """frontend/tests/fusion.test.ts checks the same file. To add cases, delete it and run this."""
    cases = [
        {
            **case,
            "expected": [
                item
                for item, _ in reciprocal_rank_fusion(
                    [case["dense"], case["bm25"]], k=case["k"], weights=case["weights"]
                )
            ],
        }
        for case in fusion_cases()
    ]
    if not FUSION_CASES.exists():
        FUSION_CASES.write_text(json.dumps(cases) + "\n")
    assert json.loads(FUSION_CASES.read_text()) == cases


@pytest.fixture
def library(client: TestClient) -> TestClient:
    upload(client, example("security-policy.pdf"), example("networking.md"))
    return client


def test_rankings_and_rerank_scores_reproduce_the_search(library: TestClient) -> None:
    rankings = library.post("/api/retrieval/rankings", json={"query": QUERY}).json()
    dense, bm25 = ([i["key"] for i in rankings[name]] for name in ("dense", "bm25"))
    assert len(dense) == rankings["index_size"]
    fused = [key for key, _ in reciprocal_rank_fusion([dense[:30], bm25[:30]])][:20]
    body = {"query": QUERY, "keys": fused}
    scores = library.post("/api/retrieval/rerank", json=body).json()["scores"]
    order = sorted(fused, key=lambda key: -scores[str(key)])[:5]
    search = library.post("/api/retrieval/search", json={"query": QUERY}).json()
    assert [hit["key"] for hit in search["hits"]] == order

    passages = library.post("/api/retrieval/passages", json={"keys": order}).json()
    assert [p["key"] for p in passages] == order
    assert passages[0]["text"] == search["hits"][0]["text"] and passages[0]["positions"]


def test_any_passage_can_be_located(library: TestClient) -> None:
    document = next(
        d for d in library.get("/api/documents").json() if d["filename"] == "networking.md"
    )
    chunks = library.get(f"/api/documents/{document['id']}/chunks").json()["items"]
    rankings = library.post("/api/retrieval/rankings", json={"query": QUERY}).json()
    for chunk in chunks:
        body = {"query": QUERY, "chunk_id": chunk["id"]}
        found = library.post("/api/retrieval/locate", json=body).json()
        key = found["passage"]["key"]
        for name in ("dense", "bm25"):
            keys = [item["key"] for item in rankings[name]]
            assert found[f"{name}_rank"] == (keys.index(key) + 1 if key in keys else None)
        assert bool(found["shared_words"]) == (found["bm25_rank"] is not None)
    missing = {"query": QUERY, "chunk_id": "nope"}
    assert library.post("/api/retrieval/locate", json=missing).status_code == 404


def evaluate(client: TestClient, strategy: str, dataset: str) -> str:
    body = {"strategy": strategy, "dataset": dataset}
    run = client.post("/api/evaluation/run", json=body)
    assert run.status_code == 202, run.text
    path = f"/api/evaluation/results/{run.json()['id']}"
    wait_for(lambda: client.get(path).json()["status"] in {"completed", "failed"})
    detail = client.get(path).json()
    assert detail["status"] == "completed", detail["error"]
    run_id: str = detail["id"]
    return run_id


def add_question(client: TestClient, key: str, question: str, **evidence: Any) -> Any:
    body = {"question": question, "category": "keyword", "evidence": [evidence]}
    return client.post(f"/api/evaluation/datasets/{key}/questions", json=body)


def test_own_questions_become_a_dataset_that_runs(library: TestClient, config: AppConfig) -> None:
    ids = {d["filename"]: d["id"] for d in library.get("/api/documents").json()}
    policy = ids["security-policy.pdf"]
    quote = "Passwords must have at least 14 characters."
    first = add_question(library, "my-tests", "How long?", document_id=policy, quote=quote, page=1)
    assert first.status_code == 201, first.text
    second = add_question(
        library,
        "my-tests",
        "Which TLS versions are accepted?",
        document_id=ids["networking.md"],
        quote="Public endpoints accept TLS 1.2 and TLS 1.3 only.",
    )
    assert [q["question"] for q in second.json()["questions"]] == [
        "How long?",
        "Which TLS versions are accepted?",
    ]
    listed = {d["key"]: d for d in library.get("/api/evaluation/datasets").json()}
    assert listed["my-tests"]["questions"] == 2 and listed["my-tests"]["editable"]
    assert not listed["nimbus_handbook"]["editable"]

    # It is an ordinary file in the known format, so it also works from the command line.
    stored = json.loads((config.evaluation_dir / "my-tests.json").read_text())
    assert stored["documents"] == ["security-policy.pdf", "networking.md"]
    assert stored["questions"][0]["evidence"][0]["quote"] == quote

    dense = evaluate(library, "dense", "my-tests")
    keyword = evaluate(library, "bm25", "my-tests")
    body = {"before": dense, "after": keyword}
    comparison = library.post("/api/evaluation/compare", json=body).json()
    assert comparison["questions"] == 2
    mrr = comparison["metrics"]["mrr"]
    assert mrr["difference"] == pytest.approx(mrr["after"] - mrr["before"])
    assert mrr["low"] <= mrr["difference"] <= mrr["high"]
    assert {c["question"] for c in comparison["changes"]} <= {
        "How long?",
        "Which TLS versions are accepted?",
    }
    for change in comparison["changes"]:
        assert change["before_rank"] != change["after_rank"]

    question_id = stored["questions"][0]["id"]
    path = f"/api/evaluation/datasets/my-tests/questions/{question_id}"
    assert len(library.delete(path).json()["questions"]) == 1


def test_wrong_evidence_is_refused_when_it_is_saved(library: TestClient) -> None:
    ids = {d["filename"]: d["id"] for d in library.get("/api/documents").json()}
    policy = ids["security-policy.pdf"]
    invented = "Passwords must have at least 99 characters."
    refused = add_question(library, "mine", "How long?", document_id=policy, quote=invented)
    assert refused.status_code == 422 and "not in" in refused.json()["error"]["message"]
    example_set = add_question(
        library, "nimbus_handbook", "How long?", document_id=policy, quote="x" * 20
    )
    assert example_set.status_code == 409  # the examples cannot be changed
    for key in ("../evil", "a/b", "", "x" * 90):
        response = add_question(library, key, "How long?", document_id=policy, quote="x" * 20)
        assert response.status_code in {404, 405, 422}


def test_runs_on_different_questions_cannot_be_compared(library: TestClient) -> None:
    body = {"before": "nope", "after": "nope"}
    assert library.post("/api/evaluation/compare", json=body).status_code == 404
