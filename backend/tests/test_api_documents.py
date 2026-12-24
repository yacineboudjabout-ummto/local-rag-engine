from collections.abc import Callable
from pathlib import Path
from typing import Any

import pymupdf
from fastapi.testclient import TestClient

from app.core.config import AppConfig
from app.ingestion.cleaning import normalize_characters
from tests.conftest import example, make_pdf, upload, wait_for


def search(client: TestClient, query: str, **extra: Any) -> dict[str, Any]:
    response = client.post("/api/retrieval/search", json={"query": query, **extra})
    assert response.status_code == 200, response.text
    result: dict[str, Any] = response.json()
    return result


def test_ingests_pdf_and_markdown_with_metadata(client: TestClient) -> None:
    pdf, markdown = upload(
        client, example("disaster-recovery.pdf"), example("error-code-reference.md")
    )
    assert (pdf["status"], pdf["file_type"], pdf["page_count"]) == ("ready", "pdf", 3)
    assert pdf["title"] == "Disaster Recovery Plan"
    assert pdf["metadata"]["author"] == "Nimbus Reliability Team"
    assert (markdown["status"], markdown["page_count"]) == ("ready", None)
    assert pdf["progress"] == 1 and pdf["chunk_count"] > 3 and pdf["token_count"] > 100

    chunks = client.get(f"/api/documents/{pdf['id']}/chunks").json()
    assert chunks["total"] == pdf["chunk_count"]
    assert [c["chunk_index"] for c in chunks["items"]] == list(range(chunks["total"]))
    assert {c["page_number"] for c in chunks["items"]} == {1, 2, 3}

    text = client.get(f"/api/documents/{pdf['id']}/text").json()["sections"]
    assert any("revoking its storage lease" in s["text"] for s in text)


def test_every_chunk_is_really_on_the_page_it_claims(client: TestClient) -> None:
    [document] = upload(client, example("security-policy.pdf"))
    chunks = client.get(f"/api/documents/{document['id']}/chunks").json()["items"]
    with pymupdf.open(stream=example("security-policy.pdf")[1], filetype="pdf") as pdf:
        pages = {
            n: " ".join(normalize_characters(page.get_text()).split())
            for n, page in enumerate(pdf, start=1)
        }
    for chunk in chunks:
        opening = " ".join(chunk["text"].split()[:6])
        assert opening in pages[chunk["page_number"]]


def test_chunk_pagination(client: TestClient) -> None:
    [document] = upload(client, example("python-sdk.md"))
    page = client.get(f"/api/documents/{document['id']}/chunks?offset=1&limit=2").json()
    assert [c["chunk_index"] for c in page["items"]] == [1, 2]


def test_duplicates_are_rejected_even_under_another_name(client: TestClient) -> None:
    [original] = upload(client, example("python-sdk.md"))
    content = example("python-sdk.md")[1]
    response = client.post("/api/documents/upload", files={"files": ("copy.md", content)})
    assert response.status_code == 409
    error = response.json()["error"]
    assert error["code"] == "duplicate_document"
    assert error["details"]["rejected"][0]["existing_document_id"] == original["id"]
    assert len(client.get("/api/documents").json()) == 1


def test_good_files_are_accepted_next_to_bad_ones(client: TestClient) -> None:
    response = client.post(
        "/api/documents/upload",
        files=[("files", ("good.md", b"# Fine\n\nText.")), ("files", ("bad.exe", b"MZ"))],
    )
    assert response.status_code == 202
    body = response.json()
    assert [d["filename"] for d in body["accepted"]] == ["good.md"]
    assert body["rejected"][0]["code"] == "unsupported_file"


def test_upload_validation(client: TestClient, config: AppConfig) -> None:
    cases: list[tuple[str, bytes, int]] = [
        ("notes.txt", b"text", 415),
        ("fake.pdf", b"just text", 415),
        ("binary.md", b"abc\x00def", 415),
        ("empty.md", b"", 422),
        ("large.md", b"x" * (1024 * 1024 + 1), 413),
    ]
    for name, content, status in cases:
        response = client.post("/api/documents/upload", files={"files": (name, content)})
        assert response.status_code == status, name
        assert set(response.json()["error"]) == {"code", "message", "details"}
    assert [p.name for p in config.documents_dir.iterdir()] == []
    many = [("files", (f"{n}.md", b"x")) for n in range(6)]
    assert client.post("/api/documents/upload", files=many).status_code == 422
    assert client.post("/api/documents/upload").status_code == 422


def test_file_names_cannot_escape_the_data_directory(client: TestClient, config: AppConfig) -> None:
    [document] = upload(client, ("../../../etc/evil.md", b"# Title\n\nHarmless text."))
    assert document["filename"] == "evil.md"
    assert [p.name for p in config.documents_dir.iterdir()] == [f"{document['id']}.md"]


def test_unreadable_document_fails_with_a_reason(client: TestClient, tmp_path: Path) -> None:
    scan = make_pdf(tmp_path / "scan.pdf", [[]])
    [document] = upload(client, ("scan.pdf", scan.read_bytes()))
    assert document["status"] == "failed"
    assert "OCR" in document["error"]
    assert document["chunk_count"] == 0


def test_delete_removes_everything(client: TestClient, config: AppConfig) -> None:
    kept, removed = upload(client, example("python-sdk.md"), example("networking.md"))
    assert search(client, "netprobe", strategy="bm25")["hits"]
    assert client.delete(f"/api/documents/{removed['id']}").status_code == 204
    assert client.get(f"/api/documents/{removed['id']}").status_code == 404
    assert client.delete(f"/api/documents/{removed['id']}").status_code == 404
    assert search(client, "netprobe", strategy="bm25")["hits"] == []
    dense = search(client, "netprobe", strategy="dense", params={"final_top_k": 50})
    assert {h["document_id"] for h in dense["hits"]} == {kept["id"]}
    assert len(list(config.documents_dir.iterdir())) == 1


def test_reindex_uses_the_new_chunk_size(client: TestClient) -> None:
    [document] = upload(client, example("employee-handbook.md"))
    client.put("/api/settings", json={"chunking": {"chunk_size": 60, "chunk_overlap": 0}})
    response = client.post(f"/api/documents/{document['id']}/reindex")
    assert response.status_code == 202

    def finished() -> dict[str, Any] | None:
        current: dict[str, Any] = client.get(f"/api/documents/{document['id']}").json()
        return current if current["status"] == "ready" else None

    after = wait_for(finished)
    assert after["chunk_count"] > document["chunk_count"]
    assert after["metadata"]["chunk_size"] == 60
    assert client.get("/api/health").json()["indexed_chunks"] == after["chunk_count"]


def test_failed_reindex_keeps_the_previous_version(client: TestClient, config: AppConfig) -> None:
    [document] = upload(client, example("networking.md"))
    (config.documents_dir / f"{document['id']}.md").write_bytes(b"\xff\xfe broken")
    client.post(f"/api/documents/{document['id']}/reindex")

    def finished() -> dict[str, Any] | None:
        current: dict[str, Any] = client.get(f"/api/documents/{document['id']}").json()
        return current if current["error"] else None

    assert wait_for(finished)["status"] == "ready"
    assert search(client, "netprobe", strategy="bm25")["hits"]


def test_library_survives_a_restart(make_client: Callable[[], TestClient]) -> None:
    first = make_client()
    upload(first, example("networking.md"), example("security-policy.pdf"))
    before = search(first, "How are services encrypted?", strategy="hybrid")
    first.__exit__(None, None, None)

    second = make_client()
    after = search(second, "How are services encrypted?", strategy="hybrid")
    assert after["hits"] == before["hits"] != []
    assert len(second.get("/api/documents").json()) == 2


def test_interrupted_ingestion_resumes(
    make_client: Callable[[], TestClient], config: AppConfig
) -> None:
    from app.database.engine import Database
    from app.database.repositories import DocumentRepository

    first = make_client()
    [document] = upload(first, example("networking.md"))
    first.__exit__(None, None, None)
    database = Database(config.database_path)
    DocumentRepository(database).update(document["id"], status="processing", progress=0.4)
    database.dispose()

    second = make_client()
    wait_for(lambda: second.get(f"/api/documents/{document['id']}").json()["status"] == "ready")


def test_rebuild(client: TestClient) -> None:
    assert client.post("/api/index/rebuild").status_code == 409
    upload(client, example("networking.md"), example("python-sdk.md"))
    client.put("/api/settings", json={"chunking": {"chunk_size": 80, "chunk_overlap": 10}})
    before = client.get("/api/health").json()["indexed_chunks"]
    assert client.post("/api/index/rebuild").json() == {"documents": 2}
    wait_for(lambda: all(d["status"] == "ready" for d in client.get("/api/documents").json()))
    assert client.get("/api/health").json()["indexed_chunks"] > before
    assert search(client, "netprobe", strategy="bm25")["hits"]
