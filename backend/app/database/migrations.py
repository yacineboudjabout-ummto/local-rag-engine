"""Brings an existing library to the current schema.

``PRAGMA user_version`` records how many entries of ``MIGRATIONS`` a file has seen; libraries of
version 1.0 have 0. Before anything changes the file is copied to ``backups/``. All pending
migrations run in one transaction, so a failure leaves the library exactly as it was.

A new library is created from the ORM tables directly. A test checks that both ways lead to the
same schema, so every change to ``tables.py`` needs a migration here. Released migrations are
never edited.
"""

from __future__ import annotations

import json
import logging
import sqlite3
from collections.abc import Callable
from contextlib import closing
from datetime import datetime
from pathlib import Path

from app.core.errors import AppError

logger = logging.getLogger(__name__)

Migration = Callable[[sqlite3.Connection], None]


class DatabaseUpgradeError(AppError):
    code = "database_upgrade_failed"


def _record_how_documents_were_built(connection: sqlite3.Connection) -> None:
    """2.0 can tell which documents need rebuilding. 1.0 noted only the chunk size it used."""
    connection.execute("ALTER TABLE documents ADD COLUMN build JSON")
    rows = connection.execute("SELECT id, metadata FROM documents WHERE chunk_count > 0").fetchall()
    for document_id, metadata in rows:
        size = json.loads(metadata or "{}").get("chunk_size")
        build = {"chunk_size": size, "chunk_overlap": None, "pipeline": 1}
        connection.execute(
            "UPDATE documents SET build = ? WHERE id = ?", (json.dumps(build), document_id)
        )
    # The relevance limit was one number for every reranker. Its old default now means "use the
    # value measured for the reranker"; a number the user chose stays.
    row = connection.execute("SELECT value FROM settings WHERE key = 'runtime'").fetchone()
    if row is not None:
        settings = json.loads(row[0])
        if settings.get("llm", {}).get("min_relevance") == -10.5:
            settings["llm"]["min_relevance"] = None
            connection.execute(
                "UPDATE settings SET value = ? WHERE key = 'runtime'", (json.dumps(settings),)
            )


def _add_positions_collections_and_conversations(connection: sqlite3.Connection) -> None:
    for statement in (
        "ALTER TABLE chunks ADD COLUMN positions JSON",
        "ALTER TABLE documents ADD COLUMN tags JSON",
        """CREATE TABLE collections (
            id VARCHAR(32) NOT NULL PRIMARY KEY,
            name TEXT NOT NULL UNIQUE,
            created_at DATETIME NOT NULL
        )""",
        """CREATE TABLE document_collections (
            document_id VARCHAR(32) NOT NULL REFERENCES documents (id) ON DELETE CASCADE,
            collection_id VARCHAR(32) NOT NULL REFERENCES collections (id) ON DELETE CASCADE,
            PRIMARY KEY (document_id, collection_id)
        )""",
        """CREATE INDEX ix_document_collections_collection_id
            ON document_collections (collection_id)""",
        """CREATE TABLE conversations (
            id VARCHAR(32) NOT NULL PRIMARY KEY,
            title TEXT NOT NULL,
            scope JSON,
            created_at DATETIME NOT NULL,
            updated_at DATETIME NOT NULL
        )""",
        "CREATE INDEX ix_conversations_updated_at ON conversations (updated_at)",
        """CREATE TABLE exchanges (
            id VARCHAR(32) NOT NULL PRIMARY KEY,
            conversation_id VARCHAR(32) NOT NULL REFERENCES conversations (id) ON DELETE CASCADE,
            position INTEGER NOT NULL,
            question TEXT NOT NULL,
            status VARCHAR(16) NOT NULL,
            answer TEXT NOT NULL,
            strategy VARCHAR(32) NOT NULL,
            sources JSON NOT NULL,
            details JSON NOT NULL,
            created_at DATETIME NOT NULL
        )""",
        "CREATE INDEX ix_exchanges_conversation_id ON exchanges (conversation_id)",
    ):
        connection.execute(statement)


MIGRATIONS: tuple[Migration, ...] = (
    _record_how_documents_were_built,
    _add_positions_collections_and_conversations,
)
LATEST = len(MIGRATIONS)


def upgrade(path: Path) -> bool:
    """Migrate the library at ``path``. Returns False if it has no tables yet."""
    if not path.exists():
        return False
    with closing(sqlite3.connect(path, timeout=30, isolation_level=None)) as connection:
        version = int(connection.execute("PRAGMA user_version").fetchone()[0])
        if version == 0 and not _has_tables(connection):
            return False
        if version > len(MIGRATIONS):
            raise DatabaseUpgradeError(
                f"The library {path} was written by a newer version of this program. "
                "Update the program, or restore an older file from the backups folder."
            )
        if version == len(MIGRATIONS):
            return True
        backup = _back_up(connection, path, version)
        try:
            connection.execute("BEGIN IMMEDIATE")
            for migration in MIGRATIONS[version:]:
                migration(connection)
            connection.execute(f"PRAGMA user_version = {len(MIGRATIONS)}")
            connection.execute("COMMIT")
        except Exception as error:
            if connection.in_transaction:
                connection.execute("ROLLBACK")
            raise DatabaseUpgradeError(
                f"The library could not be upgraded and has not been changed. ({error}) "
                f"A copy is at {backup}."
            ) from error
        logger.info("Upgraded the library to schema %d. Backup: %s", len(MIGRATIONS), backup)
        return True


def _has_tables(connection: sqlite3.Connection) -> bool:
    found = connection.execute("SELECT 1 FROM sqlite_master WHERE name = 'documents'").fetchone()
    return found is not None


def backups_folder(library: Path) -> Path:
    return library.parent / "backups"


def copy_database(connection: sqlite3.Connection, target: Path) -> None:
    """Copy through SQLite, which includes changes that are still in the write-ahead log."""
    partial = target.with_name(target.name + ".tmp")
    try:
        partial.touch(mode=0o600)  # the library can contain an API key
        with closing(sqlite3.connect(partial)) as copy:
            connection.backup(copy)
            copy.execute("PRAGMA journal_mode=DELETE")  # one file, without -wal and -shm
        partial.replace(target)
    except (OSError, sqlite3.Error):
        if partial.parent.is_dir():
            partial.unlink(missing_ok=True)
        raise


def _back_up(connection: sqlite3.Connection, path: Path, version: int) -> Path:
    folder = backups_folder(path)
    target = folder / f"{path.stem}-schema{version}-{datetime.now():%Y%m%d-%H%M%S}.db"
    try:
        folder.mkdir(exist_ok=True)
        copy_database(connection, target)
    except (OSError, sqlite3.Error) as error:
        raise DatabaseUpgradeError(
            f"The library needs an upgrade, but no backup could be written to {folder}. "
            f"Nothing was changed. ({error})"
        ) from error
    return target
