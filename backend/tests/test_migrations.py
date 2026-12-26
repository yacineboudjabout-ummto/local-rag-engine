"""An existing library must open after an upgrade with everything in it."""

from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Any

import pytest

from app.core.config import AppConfig
from app.core.settings_store import SettingsStore
from app.database import migrations
from app.database.engine import Database
from app.database.migrations import LATEST, DatabaseUpgradeError
from app.database.repositories import (
    ChunkRepository,
    DocumentRepository,
    RunRepository,
    SettingsRepository,
)

FIXTURE = Path(__file__).parent / "fixtures" / "library-1.0.sql"  # written by the 1.0 code


@pytest.fixture
def old_library(tmp_path: Path) -> Path:
    path = tmp_path / "rag.db"
    with sqlite3.connect(path) as connection:
        connection.executescript(FIXTURE.read_text(encoding="utf-8"))
    connection.close()
    return path


def query(path: Path, sql: str) -> list[Any]:
    connection = sqlite3.connect(path)
    try:
        return connection.execute(sql).fetchall()
    finally:
        connection.close()


def schema(path: Path) -> dict[str, set[tuple[Any, ...]]]:
    """Columns and indexes per table, independent of their order and of SQL formatting."""
    result: dict[str, set[tuple[Any, ...]]] = {}
    for (table,) in query(path, "select name from sqlite_master where type = 'table'"):
        columns = query(path, f"pragma table_info({table})")
        indexes = query(path, f"pragma index_list({table})")
        result[table] = {tuple(c[1:4]) for c in columns} | {(i[2], i[3]) for i in indexes}
    return result


def open_database(path: Path) -> Database:
    database = Database(path)
    database.prepare()
    return database


def test_a_1_0_library_keeps_everything(old_library: Path) -> None:
    before = {
        table: query(old_library, f"select count(*) from {table}")[0][0]
        for table in ("documents", "chunks", "runs", "settings", "query_log")
    }
    database = open_database(old_library)
    documents = DocumentRepository(database).list_all()
    chunks = ChunkRepository(database)
    assert {d.filename for d in documents} == {"security-policy.pdf", "error-code-reference.md"}
    assert all(chunks.page(d.id, 0, 200)[1] == d.chunk_count > 0 for d in documents)
    run = RunRepository(database).list_all("evaluation")[0]
    assert run.result is not None and run.result["metrics"]["mrr"] > 0
    settings = SettingsStore(SettingsRepository(database), AppConfig(_env_file=None))
    assert settings.current.retrieval.final_top_k == 7
    assert settings.current.llm.model == "kept-model"
    assert settings.api_key() == "fixture-key-not-real"
    database.dispose()
    for table, count in before.items():
        assert query(old_library, f"select count(*) from {table}")[0][0] == count


def test_the_library_is_backed_up_before_it_changes(old_library: Path) -> None:
    original = "\n".join(sqlite3.connect(old_library).iterdump())
    open_database(old_library).dispose()
    (backup,) = (old_library.parent / "backups").glob("*.db")
    assert "\n".join(sqlite3.connect(backup).iterdump()) == original
    assert backup.stat().st_mode & 0o077 == 0  # it can contain an API key


def test_opening_twice_migrates_once(old_library: Path) -> None:
    open_database(old_library).dispose()
    first = "\n".join(sqlite3.connect(old_library).iterdump())
    open_database(old_library).dispose()
    assert "\n".join(sqlite3.connect(old_library).iterdump()) == first
    assert len(list((old_library.parent / "backups").glob("*.db"))) == 1


def test_a_new_library_has_the_same_schema_as_a_migrated_one(
    old_library: Path, tmp_path: Path
) -> None:
    open_database(old_library).dispose()
    fresh = tmp_path / "fresh" / "rag.db"
    open_database(fresh).dispose()
    assert schema(fresh) == schema(old_library)
    assert query(fresh, "pragma user_version") == [(LATEST,)]
    assert not (fresh.parent / "backups").exists()


def test_a_failing_migration_changes_nothing(
    old_library: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken(connection: sqlite3.Connection) -> None:
        connection.execute("create table half_done (id integer)")
        connection.execute("delete from chunks")
        raise sqlite3.OperationalError("disk full")

    monkeypatch.setattr(migrations, "MIGRATIONS", (*migrations.MIGRATIONS, broken))
    original = "\n".join(sqlite3.connect(old_library).iterdump())
    with pytest.raises(DatabaseUpgradeError, match="has not been changed"):
        open_database(old_library)
    assert "\n".join(sqlite3.connect(old_library).iterdump()) == original


def test_no_backup_means_no_migration(old_library: Path) -> None:
    (old_library.parent / "backups").write_text("a file where the folder should be")
    original = "\n".join(sqlite3.connect(old_library).iterdump())
    with pytest.raises(DatabaseUpgradeError, match="backup"):
        open_database(old_library)
    assert "\n".join(sqlite3.connect(old_library).iterdump()) == original


def test_a_newer_library_is_refused(old_library: Path) -> None:
    with sqlite3.connect(old_library) as connection:
        connection.execute(f"pragma user_version = {LATEST + 1}")
    connection.close()
    with pytest.raises(DatabaseUpgradeError, match="newer version"):
        open_database(old_library)


def test_one_bad_section_does_not_cost_the_other_settings(tmp_path: Path) -> None:
    database = open_database(tmp_path / "rag.db")
    repository = SettingsRepository(database)
    store = SettingsStore(repository, AppConfig(_env_file=None))
    saved = store.current.model_dump(mode="json")
    saved["retrieval"]["final_top_k"] = 9
    saved["llm"].update(model="kept", from_the_future=1)  # an unknown field is dropped
    saved["chunking"]["chunk_size"] = -5  # an impossible value resets its section
    repository.set("runtime", saved)
    store = SettingsStore(repository, AppConfig(_env_file=None))
    assert store.current.retrieval.final_top_k == 9
    assert store.current.llm.model == "kept"
    assert store.current.chunking.chunk_size == 220
    assert store.reset_sections == ["chunking"]


def test_documents_from_1_0_are_marked_for_rebuilding(old_library: Path) -> None:
    database = open_database(old_library)
    builds = {d.filename: d.build for d in DocumentRepository(database).list_all()}
    expected = {"chunk_size": 220, "chunk_overlap": None, "pipeline": 1}
    chunks = ChunkRepository(database)
    stored = chunks.by_row_ids(chunks.row_ids()).values()
    assert all(chunk.positions is None for chunk in stored)  # 1.0 did not know them
    assert builds == {"security-policy.pdf": expected, "error-code-reference.md": expected}
