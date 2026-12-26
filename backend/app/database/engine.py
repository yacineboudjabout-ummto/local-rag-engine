"""SQLite engine and session factory."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session, sessionmaker

from app.database import migrations
from app.database.tables import Base


class Database:
    def __init__(self, path: Path | None) -> None:
        """``None`` creates a private in-memory database, used for benchmark corpora."""
        self._path = path
        if path is None:
            from sqlalchemy.pool import StaticPool

            self.engine = create_engine(
                "sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False}
            )
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            self.engine = create_engine(
                f"sqlite:///{path}", connect_args={"check_same_thread": False, "timeout": 30}
            )
        event.listen(self.engine, "connect", _set_pragmas)
        self._sessions = sessionmaker(self.engine, expire_on_commit=False)

    def prepare(self) -> None:
        """Create a new library, or bring an existing one to the current schema."""
        if self._path is not None and migrations.upgrade(self._path):
            return
        Base.metadata.create_all(self.engine)
        with self.engine.begin() as connection:
            connection.exec_driver_sql(f"PRAGMA user_version = {migrations.LATEST}")

    def back_up(self, target: Path) -> None:
        """A consistent copy, also while the library is in use."""
        connection = self.engine.raw_connection()
        try:
            assert connection.driver_connection is not None
            migrations.copy_database(connection.driver_connection, target)
        finally:
            connection.close()

    def purge(self) -> None:
        """Take deleted text out of the write-ahead log. In the library itself ``secure_delete``
        has overwritten it."""
        with self.engine.connect() as connection:
            connection.exec_driver_sql("PRAGMA wal_checkpoint(TRUNCATE)")

    @contextmanager
    def session(self) -> Iterator[Session]:
        """One transaction: commits on success, rolls back on any error."""
        with self._sessions() as session, session.begin():
            yield session

    def dispose(self) -> None:
        self.engine.dispose()


def _set_pragmas(connection: Any, _record: Any) -> None:
    cursor = connection.cursor()
    # WAL lets searches read while an ingestion job writes.
    cursor.execute("PRAGMA journal_mode=WAL")
    cursor.execute("PRAGMA synchronous=NORMAL")
    cursor.execute("PRAGMA foreign_keys=ON")
    # Deleted conversations and documents are overwritten, not only marked as free.
    cursor.execute("PRAGMA secure_delete=ON")
    cursor.close()
