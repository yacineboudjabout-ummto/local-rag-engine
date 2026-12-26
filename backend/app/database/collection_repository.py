"""Collections, tags and the passages they stand for."""

from __future__ import annotations

from collections.abc import Iterable, Sequence

from sqlalchemy import delete, func, select, update

from app.database.engine import Database
from app.database.repositories import _BATCH
from app.database.tables import ChunkRow, CollectionRow, DocumentCollectionRow, DocumentRow
from app.models.retrieval import Scope


class CollectionRepository:
    def __init__(self, db: Database) -> None:
        self._db = db

    def list_all(self) -> list[tuple[CollectionRow, int]]:
        """Every collection with the number of its documents, by name."""
        with self._db.session() as session:
            rows = session.execute(
                select(CollectionRow, func.count(DocumentCollectionRow.document_id))
                .outerjoin(DocumentCollectionRow)
                .group_by(CollectionRow.id)
            ).all()
        return sorted(((row[0], row[1]) for row in rows), key=lambda e: e[0].name.casefold())

    def create(self, collection_id: str, name: str) -> None:
        with self._db.session() as session:
            session.add(CollectionRow(id=collection_id, name=name))

    def rename(self, collection_id: str, name: str) -> None:
        with self._db.session() as session:
            session.execute(
                update(CollectionRow).where(CollectionRow.id == collection_id).values(name=name)
            )

    def delete(self, collection_id: str) -> None:
        with self._db.session() as session:
            session.execute(delete(CollectionRow).where(CollectionRow.id == collection_id))

    def by_document(self) -> dict[str, list[str]]:
        with self._db.session() as session:
            rows = session.execute(
                select(DocumentCollectionRow.document_id, DocumentCollectionRow.collection_id)
            ).all()
        found: dict[str, list[str]] = {}
        for document_id, collection_id in rows:
            found.setdefault(document_id, []).append(collection_id)
        return found

    def organize(
        self,
        document_ids: Sequence[str],
        *,
        add: Iterable[str],
        remove: Iterable[str],
        add_tags: Sequence[str],
        remove_tags: Sequence[str],
    ) -> None:
        dropped = {tag.casefold() for tag in remove_tags}
        with self._db.session() as session:
            for document_id in document_ids:
                row = session.get_one(DocumentRow, document_id)
                tags = [tag for tag in row.tags or [] if tag.casefold() not in dropped]
                present = {tag.casefold() for tag in tags}
                tags += [tag for tag in dict.fromkeys(add_tags) if tag.casefold() not in present]
                row.tags = tags or None
                for collection_id in add:
                    session.merge(
                        DocumentCollectionRow(document_id=document_id, collection_id=collection_id)
                    )
                for collection_id in remove:
                    session.execute(
                        delete(DocumentCollectionRow).where(
                            DocumentCollectionRow.document_id == document_id,
                            DocumentCollectionRow.collection_id == collection_id,
                        )
                    )

    def passages_in(self, scope: Scope) -> list[int]:
        """Row ids of all chunks inside a scope."""
        documents = set(scope.documents)
        tags = {tag.casefold() for tag in scope.tags}
        with self._db.session() as session:
            if scope.collections:
                documents.update(
                    session.scalars(
                        select(DocumentCollectionRow.document_id).where(
                            DocumentCollectionRow.collection_id.in_(scope.collections)
                        )
                    )
                )
            if tags:
                tagged = select(DocumentRow.id, DocumentRow.tags)
                documents.update(
                    document_id
                    for document_id, own in session.execute(tagged)
                    if tags & {tag.casefold() for tag in own or []}
                )
            wanted = sorted(documents)
            found: list[int] = []
            for start in range(0, len(wanted), _BATCH):
                part = wanted[start : start + _BATCH]
                found.extend(
                    session.scalars(select(ChunkRow.row_id).where(ChunkRow.document_id.in_(part)))
                )
        return found
