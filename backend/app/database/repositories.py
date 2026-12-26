"""Data access. Services use these classes instead of writing queries themselves."""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import delete, func, select, update

from app.database.engine import Database
from app.database.tables import ChunkRow, DocumentRow, QueryLogRow, RunRow, SettingRow, utcnow
from app.models.documents import DocumentStatus

# SQLite limits the number of bound parameters per statement.
_BATCH = 500


@dataclass(slots=True)
class NewChunk:
    id: str
    chunk_index: int
    page_number: int | None
    section: str | None
    text: str
    token_count: int
    metadata: dict[str, Any] = field(default_factory=dict)
    positions: dict[str, Any] | None = None

    @property
    def index_text(self) -> str:
        return compose_index_text(self.section, self.text)


@dataclass(slots=True, frozen=True)
class StoredChunk:
    """A chunk joined with the name of the document it came from."""

    row_id: int
    id: str
    document_id: str
    filename: str
    chunk_index: int
    page_number: int | None
    section: str | None
    text: str
    token_count: int
    metadata: dict[str, Any]
    positions: dict[str, Any] | None = None

    @property
    def index_text(self) -> str:
        return compose_index_text(self.section, self.text)


def compose_index_text(section: str | None, text: str) -> str:
    """Text given to the embedder, BM25 and reranker: the heading path adds context the body
    often leaves out. The stored ``text`` itself is never altered."""
    return f"{section}\n{text}" if section else text


class DocumentRepository:
    def __init__(self, db: Database) -> None:
        self._db = db

    def create(self, **fields: Any) -> DocumentRow:
        with self._db.session() as session:
            row = DocumentRow(**fields)
            session.add(row)
        return row

    def get(self, document_id: str) -> DocumentRow | None:
        with self._db.session() as session:
            return session.get(DocumentRow, document_id)

    def get_by_hash(self, content_hash: str) -> DocumentRow | None:
        with self._db.session() as session:
            return session.scalar(
                select(DocumentRow).where(DocumentRow.content_hash == content_hash)
            )

    def list_all(self) -> list[DocumentRow]:
        with self._db.session() as session:
            return list(
                session.scalars(select(DocumentRow).order_by(DocumentRow.created_at.desc()))
            )

    def with_status(self, *statuses: DocumentStatus) -> list[DocumentRow]:
        with self._db.session() as session:
            query = select(DocumentRow).where(DocumentRow.status.in_([s.value for s in statuses]))
            return list(session.scalars(query.order_by(DocumentRow.created_at)))

    def update(self, document_id: str, **fields: Any) -> None:
        fields.setdefault("updated_at", utcnow())
        with self._db.session() as session:
            session.execute(
                update(DocumentRow).where(DocumentRow.id == document_id).values(**fields)
            )

    def delete(self, document_id: str) -> None:
        with self._db.session() as session:
            session.execute(delete(DocumentRow).where(DocumentRow.id == document_id))

    def builds(self) -> list[tuple[str | None, dict[str, Any]]]:
        """Embedding model and build record of every document that has chunks."""
        with self._db.session() as session:
            rows = session.execute(
                select(DocumentRow.embedding_model, DocumentRow.build).where(
                    DocumentRow.chunk_count > 0
                )
            ).all()
        return [(row[0], row[1] or {}) for row in rows]

    def counts(self) -> dict[str, int]:
        with self._db.session() as session:
            rows = session.execute(
                select(DocumentRow.status, func.count()).group_by(DocumentRow.status)
            ).all()
        return {row[0]: row[1] for row in rows}


class ChunkRepository:
    def __init__(self, db: Database) -> None:
        self._db = db

    def replace_for_documents(
        self, chunks_by_document: dict[str, Sequence[NewChunk]]
    ) -> tuple[list[int], dict[str, list[int]]]:
        """Swap the chunks of several documents in one transaction.

        Returns the removed row ids and the new row ids per document, in chunk order.
        """
        removed: list[int] = []
        added: dict[str, list[int]] = {}
        with self._db.session() as session:
            for document_id, chunks in chunks_by_document.items():
                removed.extend(
                    session.scalars(
                        select(ChunkRow.row_id).where(ChunkRow.document_id == document_id)
                    )
                )
                session.execute(delete(ChunkRow).where(ChunkRow.document_id == document_id))
                rows = [
                    ChunkRow(
                        id=chunk.id,
                        document_id=document_id,
                        chunk_index=chunk.chunk_index,
                        page_number=chunk.page_number,
                        section=chunk.section,
                        text=chunk.text,
                        token_count=chunk.token_count,
                        meta=chunk.metadata,
                        positions=chunk.positions,
                    )
                    for chunk in chunks
                ]
                session.add_all(rows)
                session.flush()
                added[document_id] = [row.row_id for row in rows]
        return removed, added

    def openings(self) -> list[str]:
        """The beginning of every document."""
        query = select(func.substr(ChunkRow.text, 1, 300)).where(ChunkRow.chunk_index == 0)
        with self._db.session() as session:
            return list(session.scalars(query))

    def row_ids(self, document_id: str | None = None) -> list[int]:
        query = select(ChunkRow.row_id).order_by(ChunkRow.row_id)
        if document_id is not None:
            query = query.where(ChunkRow.document_id == document_id)
        with self._db.session() as session:
            return list(session.scalars(query))

    def by_row_ids(self, row_ids: Iterable[int]) -> dict[int, StoredChunk]:
        wanted = list(row_ids)
        found: dict[int, StoredChunk] = {}
        with self._db.session() as session:
            for start in range(0, len(wanted), _BATCH):
                rows = session.execute(
                    select(ChunkRow, DocumentRow.filename)
                    .join(DocumentRow, DocumentRow.id == ChunkRow.document_id)
                    .where(ChunkRow.row_id.in_(wanted[start : start + _BATCH]))
                ).all()
                for chunk, filename in rows:
                    found[chunk.row_id] = _to_stored(chunk, filename)
        return found

    def get(self, chunk_id: str) -> StoredChunk | None:
        with self._db.session() as session:
            row = session.execute(
                select(ChunkRow, DocumentRow.filename)
                .join(DocumentRow, DocumentRow.id == ChunkRow.document_id)
                .where(ChunkRow.id == chunk_id)
            ).first()
        return _to_stored(row[0], row[1]) if row else None

    def page(self, document_id: str, offset: int, limit: int) -> tuple[list[ChunkRow], int]:
        with self._db.session() as session:
            total = session.scalar(
                select(func.count())
                .select_from(ChunkRow)
                .where(ChunkRow.document_id == document_id)
            )
            rows = session.scalars(
                select(ChunkRow)
                .where(ChunkRow.document_id == document_id)
                .order_by(ChunkRow.chunk_index)
                .offset(offset)
                .limit(limit)
            )
            return list(rows), total or 0

    def count(self) -> int:
        with self._db.session() as session:
            return session.scalar(select(func.count()).select_from(ChunkRow)) or 0

    def topics(self, limit: int) -> list[tuple[str, str]]:
        """Title and heading of the section with the most text, for the latest documents."""
        length = func.sum(ChunkRow.token_count)
        with self._db.session() as session:
            rows = session.execute(
                select(DocumentRow.id, DocumentRow.title, ChunkRow.section, length)
                .join(DocumentRow, DocumentRow.id == ChunkRow.document_id)
                .where(ChunkRow.section.is_not(None), DocumentRow.title.is_not(None))
                .group_by(DocumentRow.id, ChunkRow.section)
                .order_by(DocumentRow.created_at.desc(), DocumentRow.id, length.desc())
            ).all()
        found: dict[str, tuple[str, str]] = {}
        for document_id, title, section, _ in rows:
            assert title is not None and section is not None  # the query leaves them out
            heading = section.split(" > ")[-1]
            if heading != title and len(heading) <= 60:
                found.setdefault(document_id, (title, heading))
        return list(found.values())[:limit]


def _to_stored(chunk: ChunkRow, filename: str) -> StoredChunk:
    return StoredChunk(
        row_id=chunk.row_id,
        id=chunk.id,
        document_id=chunk.document_id,
        filename=filename,
        chunk_index=chunk.chunk_index,
        page_number=chunk.page_number,
        section=chunk.section,
        text=chunk.text,
        token_count=chunk.token_count,
        metadata=chunk.meta,
        positions=chunk.positions,
    )


class QueryLogRepository:
    """Counts and timings only. Query text is deliberately not stored."""

    def __init__(self, db: Database) -> None:
        self._db = db

    def record(self, kind: str, strategy: str, retrieval_ms: float, total_ms: float) -> None:
        with self._db.session() as session:
            session.add(
                QueryLogRow(
                    kind=kind, strategy=strategy, retrieval_ms=retrieval_ms, total_ms=total_ms
                )
            )

    def summary(self) -> dict[str, Any]:
        with self._db.session() as session:
            by_kind = session.execute(
                select(QueryLogRow.kind, func.count()).group_by(QueryLogRow.kind)
            ).all()
            by_strategy = session.execute(
                select(
                    QueryLogRow.strategy, func.count(), func.avg(QueryLogRow.retrieval_ms)
                ).group_by(QueryLogRow.strategy)
            ).all()
            day_ago: datetime = utcnow() - timedelta(days=1)
            recent = session.scalar(
                select(func.count())
                .select_from(QueryLogRow)
                .where(QueryLogRow.created_at >= day_ago)
            )
        kinds: dict[str, int] = {row[0]: row[1] for row in by_kind}
        return {
            "total": sum(kinds.values()),
            "searches": kinds.get("search", 0),
            "chats": kinds.get("chat", 0),
            "last_24h": recent or 0,
            "by_strategy": {
                strategy: {"count": count, "avg_retrieval_ms": average}
                for strategy, count, average in by_strategy
            },
        }


class RunRepository:
    def __init__(self, db: Database) -> None:
        self._db = db

    def create(self, **fields: Any) -> RunRow:
        with self._db.session() as session:
            row = RunRow(**fields)
            session.add(row)
        return row

    def get(self, run_id: str, kind: str) -> RunRow | None:
        with self._db.session() as session:
            row = session.get(RunRow, run_id)
        return row if row is not None and row.kind == kind else None

    def list_all(self, kind: str, limit: int = 50) -> list[RunRow]:
        with self._db.session() as session:
            return list(
                session.scalars(
                    select(RunRow)
                    .where(RunRow.kind == kind)
                    .order_by(RunRow.created_at.desc())
                    .limit(limit)
                )
            )

    def latest_completed(self, kind: str) -> RunRow | None:
        with self._db.session() as session:
            return session.scalar(
                select(RunRow)
                .where(RunRow.kind == kind, RunRow.status == "completed")
                .order_by(RunRow.created_at.desc())
                .limit(1)
            )

    def update(self, run_id: str, **fields: Any) -> None:
        with self._db.session() as session:
            session.execute(update(RunRow).where(RunRow.id == run_id).values(**fields))

    def delete(self, run_id: str) -> None:
        with self._db.session() as session:
            session.execute(delete(RunRow).where(RunRow.id == run_id))

    def fail_unfinished(self) -> int:
        """Runs cannot resume after a restart, so say so instead of leaving them 'running'."""
        with self._db.session() as session:
            result = session.execute(
                update(RunRow)
                .where(RunRow.status.in_(["queued", "running"]))
                .values(
                    status="failed",
                    error="The server stopped before this run finished.",
                    finished_at=utcnow(),
                )
            )
            return int(getattr(result, "rowcount", 0))


class SettingsRepository:
    def __init__(self, db: Database) -> None:
        self._db = db

    def get(self, key: str) -> Any:
        with self._db.session() as session:
            row = session.get(SettingRow, key)
            return row.value if row else None

    def set(self, key: str, value: Any) -> None:
        with self._db.session() as session:
            session.merge(SettingRow(key=key, value=value))

    def delete(self, key: str) -> None:
        with self._db.session() as session:
            session.execute(delete(SettingRow).where(SettingRow.key == key))
