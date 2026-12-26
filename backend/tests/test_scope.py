"""Searching only in some documents."""

from __future__ import annotations

from typing import Any

import pytest
from fastapi.testclient import TestClient

from tests.conftest import example, upload

NAMES = ("security-policy.pdf", "networking.md", "gateway-operations.md", "billing-and-quotas.md")


@pytest.fixture
def library(client: TestClient) -> dict[str, str]:
    documents = upload(client, *(example(name) for name in NAMES))
    return {d["filename"]: d["id"] for d in documents}


def create(client: TestClient, name: str) -> str:
    response = client.post("/api/collections", json={"name": name})
    assert response.status_code == 201, response.text
    collection_id: str = response.json()["id"]
    return collection_id


def organize(client: TestClient, documents: list[str], **change: Any) -> None:
    body = {"document_ids": documents, **change}
    assert client.post("/api/documents/organize", json=body).status_code == 204


@pytest.mark.parametrize("strategy", ["dense", "bm25", "hybrid", "hybrid_rerank"])
def test_the_best_passages_of_the_scope_are_found(
    client: TestClient, library: dict[str, str], strategy: str
) -> None:
    """Filtering after the top k would leave nothing: the best passages are in other documents."""
    params = {"final_top_k": 3, "dense_top_k": 3, "bm25_top_k": 3, "rerank_candidates": 3}
    body = {"query": "How are encryption keys rotated?", "strategy": strategy, "params": params}
    everywhere = client.post("/api/retrieval/search", json=body).json()
    assert everywhere["hits"][0]["filename"] == "security-policy.pdf"
    scope = {"documents": [library["networking.md"]]}
    inside = client.post("/api/retrieval/search", json={**body, "scope": scope}).json()
    assert len(inside["hits"]) == 3 or (strategy == "bm25" and inside["hits"])
    assert {hit["filename"] for hit in inside["hits"]} == {"networking.md"}
    assert inside["index_size"] < everywhere["index_size"]


def test_collections_and_tags(client: TestClient, library: dict[str, str]) -> None:
    collection = create(client, "Security")
    organize(client, [library["security-policy.pdf"]], add_collections=[collection])
    organize(client, [library["networking.md"], library["security-policy.pdf"]], add_tags=["ops"])

    def names(**scope: list[str]) -> set[str]:
        body = {"query": "encryption", "scope": scope, "params": {"final_top_k": 50}}
        hits = client.post("/api/retrieval/search", json=body).json()["hits"]
        return {hit["filename"] for hit in hits}

    assert names(collections=[collection]) == {"security-policy.pdf"}
    assert names(tags=["ops"]) == {"security-policy.pdf", "networking.md"}
    assert names(collections=[collection], documents=[library["billing-and-quotas.md"]]) == {
        "security-policy.pdf", "billing-and-quotas.md",
    }  # fmt: skip
    assert names(collections=["gone"]) == set()  # never silently everything

    listed = client.get("/api/collections").json()
    assert [(c["name"], c["documents"]) for c in listed] == [("Security", 1)]
    document = client.get(f"/api/documents/{library['security-policy.pdf']}").json()
    assert (document["collections"], document["tags"]) == ([collection], ["ops"])
    organize(client, [library["security-policy.pdf"]], remove_tags=["ops"])
    assert names(tags=["ops"]) == {"networking.md"}


def test_managing_collections(client: TestClient, library: dict[str, str]) -> None:
    collection = create(client, "  Old   name ")
    organize(client, [library["networking.md"]], add_collections=[collection])
    path = f"/api/collections/{collection}"
    assert client.patch(path, json={"name": "New"}).json()["name"] == "New"
    assert client.post("/api/collections", json={"name": "new"}).status_code == 409
    assert client.post("/api/collections", json={"name": " "}).status_code == 422
    assert client.delete(path).status_code == 204
    assert client.get("/api/collections").json() == []
    assert client.get(f"/api/documents/{library['networking.md']}").json()["collections"] == []


def test_changes_to_unknown_things_are_refused(client: TestClient, library: dict[str, str]) -> None:
    for body in (
        {"document_ids": ["nope"], "add_tags": ["x"]},
        {"document_ids": [library["networking.md"]], "add_collections": ["nope"]},
    ):
        assert client.post("/api/documents/organize", json=body).status_code == 404
