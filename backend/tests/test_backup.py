"""A backup is one file that brings the whole library back on another computer."""

import sqlite3
import stat
import zipfile
from collections.abc import Callable
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.backup import create, restore
from app.core.config import AppConfig
from tests.conftest import FakeLLM, example, upload, use_llm, wait_for


@pytest.fixture
def backup(client: TestClient, tmp_path: Path, config: AppConfig, llm: FakeLLM) -> Path:
    upload(client, example("security-policy.pdf"), example("python-sdk.md"))
    use_llm(client, "openai")
    client.put("/api/settings", json={"llm_api_key": "sk-secret1"})
    client.put("/api/settings", json={"privacy": {"store_conversations": True}})
    talk = client.post("/api/conversations", json={}).json()
    question = {"question": "When do laptops lock?", "conversation_id": talk["id"]}
    assert client.post("/api/chat", json=question).status_code == 200
    return create(config, tmp_path / "library.zip")  # while the application is running


def test_a_backup_restores_documents_conversations_and_settings(
    backup: Path, make_client: Callable[[], TestClient], client: TestClient, config: AppConfig
) -> None:
    before = client.get("/api/documents").json()
    moved = restore(config, backup)
    assert moved is not None and (moved / "rag.db").is_file()  # what was there is kept

    again = make_client()
    assert [d["id"] for d in again.get("/api/documents").json()] == [d["id"] for d in before]
    assert len(again.get("/api/conversations").json()) == 1
    settings = again.get("/api/settings").json()
    assert settings["llm"]["provider"] == "openai"
    assert settings["llm_api_key_set"] is False
    wait_for(lambda: again.get("/api/health").json()["preparing"] is None)
    found = again.post("/api/retrieval/search", json={"query": "When do laptops lock?"}).json()
    assert found["hits"][0]["filename"] == "security-policy.pdf"


def test_a_backup_is_private_and_holds_no_api_key(backup: Path, tmp_path: Path) -> None:
    assert stat.S_IMODE(backup.stat().st_mode) == 0o600
    with zipfile.ZipFile(backup) as archive:
        names = archive.namelist()
        archive.extract("rag.db", tmp_path / "x")
    assert not any(name.startswith("indexes") for name in names)
    assert b"sk-secret1" not in (tmp_path / "x" / "rag.db").read_bytes()
    with sqlite3.connect(tmp_path / "x" / "rag.db") as database:
        assert database.execute("PRAGMA integrity_check").fetchone() == ("ok",)


def test_an_existing_file_is_not_overwritten(backup: Path, config: AppConfig) -> None:
    with pytest.raises(SystemExit, match="exists"):
        create(config, backup)


@pytest.mark.parametrize("name", ["../outside.txt", "/etc/outside", "documents/../../x", "other/x"])
def test_a_manipulated_backup_is_refused(tmp_path: Path, config: AppConfig, name: str) -> None:
    path = tmp_path / "bad.zip"
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("rag.db", b"")
        archive.writestr(name, b"x")
    config.ensure_directories()
    with pytest.raises(SystemExit, match="not a backup"):
        restore(config, path)
    assert not (tmp_path / "outside.txt").exists()


def test_nothing_is_restored_while_the_application_runs(
    client: TestClient, backup: Path, config: AppConfig, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("app.backup.is_running", lambda config: True)
    with pytest.raises(SystemExit, match="Stop"):
        restore(config, backup)
