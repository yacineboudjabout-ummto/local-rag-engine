"""Datasets, evaluation runs and benchmark runs."""

import csv
import io
import json
from collections.abc import Callable
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.benchmarking.export import summary_csv
from app.core.config import AppConfig
from app.core.errors import InvalidInputError, NotFoundError
from app.database.repositories import StoredChunk
from app.evaluation.dataset import DatasetCatalog, Evidence, Question, resolve_evidence
from tests.conftest import EXAMPLES, FakeLLM, use_llm, wait_for


def write_small_dataset(config: AppConfig) -> None:
    dataset = {
        "name": "Small",
        "version": "1",
        "description": "Two documents, three questions",
        "documents": ["error-code-reference.md", "employee-handbook.md"],
        "questions": [
            {
                "id": "q1",
                "category": "keyword",
                "question": "GW-409",
                "evidence": [
                    {
                        "document": "error-code-reference.md",
                        "quote": "GW-409: Two requests used the same idempotency key",
                    }
                ],
            },
            {
                "id": "q2",
                "category": "semantic",
                "question": "How much time off do new parents get?",
                "evidence": [
                    {
                        "document": "employee-handbook.md",
                        "quote": "Parents receive 20 weeks of fully paid leave",
                    }
                ],
            },
            {
                "id": "q3",
                "category": "multi",
                "question": "How are failed payments and travel expenses handled?",
                "evidence": [
                    {
                        "document": "error-code-reference.md",
                        "quote": "BIL-301: The payment method was declined",
                    },
                    {
                        "document": "employee-handbook.md",
                        "quote": "Submit expenses by the fifth day of the following month",
                    },
                ],
            },
        ],
    }
    config.evaluation_dir.mkdir(parents=True, exist_ok=True)
    (config.evaluation_dir / "small.json").write_text(json.dumps(dataset))


def run(client: TestClient, kind: str, **body: Any) -> dict[str, Any]:
    response = client.post(f"/api/{kind}/run", json={"dataset": "small", **body})
    assert response.status_code == 202, response.text
    path = f"/api/{kind}/results/{response.json()['id']}"
    assert client.get(path).json()["result"] is None  # nothing is reported before it is measured

    def finished() -> dict[str, Any] | None:
        current: dict[str, Any] = client.get(path).json()
        return current if current["status"] in {"completed", "failed"} else None

    result: dict[str, Any] = wait_for(finished)
    return result


# ---------------------------------------------------------------- datasets


def chunk(identifier: str, text: str, page: int | None = None) -> StoredChunk:
    return StoredChunk(1, identifier, "d", "a.pdf", 0, page, None, text, 1, {})


def question(quote: str, page: int | None = None) -> Question:
    evidence = [Evidence(document="a.pdf", quote=quote, page=page)]
    return Question(id="q", question="Why?", category="mixed", evidence=evidence)


def test_evidence_is_found_despite_formatting() -> None:
    chunks = [chunk("one", "Something else."), chunk("two", "The  “quick” brown\nfox | jumps.")]
    assert resolve_evidence(question('the "quick" brown fox jumps'), chunks) == [{"two"}]


def test_evidence_in_overlapping_chunks_and_on_pages() -> None:
    text = "The quick brown fox jumps."
    chunks = [chunk("one", text, 1), chunk("two", text, 1), chunk("three", text, 2)]
    assert resolve_evidence(question(text, page=1), chunks) == [{"one", "two"}]


def test_evidence_cut_by_a_chunk_boundary() -> None:
    chunks = [chunk("one", "Intro. The quick brown fox"), chunk("two", "jumps far. More text.")]
    assert resolve_evidence(question("The quick brown fox jumps far"), chunks) == [{"one"}]


def test_missing_evidence_is_an_error_not_a_zero() -> None:
    with pytest.raises(InvalidInputError, match="was not found"):
        resolve_evidence(question("words that are nowhere"), [chunk("one", "Other text.")])


def test_catalog(config: AppConfig) -> None:
    catalog = DatasetCatalog([EXAMPLES / "evaluation_dataset"], [EXAMPLES / "documents"])
    loaded = catalog.load("nimbus_handbook")
    assert len(loaded.document_paths) == 14 and len(loaded.dataset.questions) == 56
    for key in ("missing", "../nimbus_handbook"):
        with pytest.raises(NotFoundError):
            catalog.load(key)


# -------------------------------------------------------------- evaluation


def test_evaluation_without_llm(client: TestClient, config: AppConfig) -> None:
    write_small_dataset(config)
    detail = run(client, "evaluation", strategy="hybrid")
    assert detail["status"] == "completed", detail["error"]
    result = detail["result"]
    assert result["strategy"] == "hybrid"
    assert set(result["metrics"]) >= {"recall@1", "recall@10", "precision@5", "mrr", "ndcg@10"}
    assert result["metrics"]["recall@10"] == 1
    assert result["generation"]["faithfulness"] is None
    assert result["generation"]["status"] == "unavailable"
    assert "generation" not in result["latency_ms"]
    assert detail["summary"]["faithfulness"] is None
    # The user's own library is not touched.
    assert client.get("/api/documents").json() == []


def answer_and_judge(decide: Callable[[str, str], bool]) -> Callable[[list[dict[str, str]]], str]:
    """``decide`` gets the sources and one statement."""

    def reply(messages: list[dict[str, str]]) -> str:
        if not messages[0]["content"].startswith("You check whether statements"):
            return "The moon is made of cheese [Source 1]. And this is so."
        sources, statements = messages[1]["content"].split("\n\nStatements:\n")
        verdicts = {}
        for line in statements.splitlines():
            number, statement = line.split(". ", 1)
            verdicts[number] = decide(sources, statement)
        return json.dumps(verdicts)

    return reply


def test_evaluation_with_a_reliable_judge(
    client: TestClient, config: AppConfig, llm: FakeLLM
) -> None:
    write_small_dataset(config)
    use_llm(client)
    client.put("/api/settings", json={"evaluation": {"judge_model": "big-judge"}})
    llm.reply = answer_and_judge(lambda sources, s: s in sources or s == "And this is so.")
    result = run(client, "evaluation")["result"]
    generation = result["generation"]
    assert generation["judge_accuracy"] == 1
    assert generation["control_statements"] >= 3
    assert generation["faithfulness"] == 0.5
    assert (generation["model"], generation["judge_model"]) == ("test-model", "big-judge")
    assert {json.loads(r.content)["model"] for r in llm.requests if r.content} == {
        "test-model",
        "big-judge",
    }
    assert (generation["judged_answers"], generation["answers_with_citations"]) == (3, 3)
    assert result["latency_ms"]["generation"]["samples"] == 3
    assert result["questions"][0]["statements"][0]["supported"] is False


def test_a_guessing_judge_gives_no_score(
    client: TestClient, config: AppConfig, llm: FakeLLM
) -> None:
    write_small_dataset(config)
    use_llm(client)
    llm.reply = answer_and_judge(lambda sources, statement: True)
    detail = run(client, "evaluation")
    generation = detail["result"]["generation"]
    assert generation["faithfulness"] is None and detail["summary"]["faithfulness"] is None
    assert generation["judge_accuracy"] < 0.8
    assert "not a reliable judge" in generation["reason"]
    assert all(q["faithfulness"] is None for q in detail["result"]["questions"])


def test_unreadable_judge_gives_no_score(
    client: TestClient, config: AppConfig, llm: FakeLLM
) -> None:
    write_small_dataset(config)
    use_llm(client)
    llm.reply = lambda messages: "Looks good to me [Source 1]."
    generation = run(client, "evaluation")["result"]["generation"]
    assert generation["faithfulness"] is None
    assert generation["generated_answers"] == 3


# --------------------------------------------------------------- benchmark


def test_benchmark(client: TestClient, config: AppConfig) -> None:
    write_small_dataset(config)
    detail = run(client, "benchmark", repeats=2)
    assert detail["status"] == "completed", detail["error"]
    result = detail["result"]
    strategies = result["strategies"]
    assert list(strategies) == ["dense", "bm25", "hybrid", "hybrid_rerank"]
    for name, data in strategies.items():
        assert data["latency_ms"]["total"]["samples"] == 6  # 3 questions, 2 passes
        assert data["latency_ms"]["total"]["mean"] >= data["latency_ms"]["retrieval"]["mean"] > 0
        assert ("rerank" in data["latency_ms"]) == (name == "hybrid_rerank")
        # The averages can be recomputed from the per-question results.
        scores = [q["strategies"][name]["metrics"]["mrr"] for q in result["questions"]]
        assert data["metrics"]["mrr"] == pytest.approx(sum(scores) / 3)
    assert strategies["bm25"]["by_category"]["keyword"]["recall@1"] == 1
    assert result["protocol"]["rankings_changed_between_repeats"] == 0
    assert result["environment"]["cpu"] and result["environment"]["packages"]["torch"]

    exported = {p.name for p in (config.benchmarks_dir / detail["id"]).iterdir()}
    assert {"results.json", "summary.csv", "questions.csv", "quality.png"} <= exported

    url = f"/api/benchmark/results/{detail['id']}/export"
    rows = list(csv.DictReader(io.StringIO(client.get(url, params={"format": "csv"}).text)))
    assert float(rows[0]["dense"]) == pytest.approx(
        strategies["dense"]["metrics"][rows[0]["metric"]], abs=1e-6
    )
    assert client.get(url).json()["result"] == result
    assert client.get("/api/stats").json()["latest_benchmark"]["id"] == detail["id"]
    assert summary_csv(result).startswith("metric,dense,bm25,hybrid,hybrid_rerank\n")


def test_a_broken_dataset_does_not_hide_the_others(client: TestClient, config: AppConfig) -> None:
    (config.evaluation_dir / "typo.json").write_text("{broken")
    listed = {d["key"]: d for d in client.get("/api/evaluation/datasets").json()}
    assert listed["nimbus_handbook"]["problem"] is None
    assert listed["nimbus_handbook"]["questions"] == 56
    assert "invalid" in listed["typo"]["problem"]


def test_one_run_at_a_time_and_unknown_datasets(client: TestClient, config: AppConfig) -> None:
    write_small_dataset(config)
    assert client.post("/api/benchmark/run", json={"dataset": "nope"}).status_code == 404
    first = client.post("/api/benchmark/run", json={"dataset": "small", "repeats": 3})
    assert first.status_code == 202
    second = client.post("/api/evaluation/run", json={"dataset": "small"})
    assert second.status_code == 409
    path = f"/api/benchmark/results/{first.json()['id']}"
    wait_for(lambda: client.get(path).json()["status"] == "completed")


def test_interrupted_runs_are_reported_as_failed(
    make_client: Callable[[], TestClient], config: AppConfig
) -> None:
    write_small_dataset(config)
    first = make_client()
    started = first.post("/api/benchmark/run", json={"dataset": "small", "repeats": 50}).json()
    first.__exit__(None, None, None)
    detail = make_client().get(f"/api/benchmark/results/{started['id']}").json()
    assert (detail["status"], detail["result"]) == ("failed", None)
    assert "stopped" in detail["error"]
