"""Stored conversations. Used only after the user has chosen to keep them."""

from __future__ import annotations

from typing import Any

from sqlalchemy import delete, func, select, update

from app.database.engine import Database
from app.database.tables import ConversationRow, ExchangeRow, utcnow


class ConversationRepository:
    def __init__(self, db: Database) -> None:
        self._db = db

    def create(self, conversation_id: str, scope: dict[str, Any] | None) -> None:
        with self._db.session() as session:
            session.add(ConversationRow(id=conversation_id, title="", scope=scope))

    def get(self, conversation_id: str) -> ConversationRow | None:
        with self._db.session() as session:
            return session.get(ConversationRow, conversation_id)

    def list_all(self) -> list[tuple[ConversationRow, int]]:
        """Conversations with at least one question, the latest first."""
        with self._db.session() as session:
            rows = session.execute(
                select(ConversationRow, func.count(ExchangeRow.id))
                .join(ExchangeRow)
                .group_by(ConversationRow.id)
                .order_by(ConversationRow.updated_at.desc())
            ).all()
        return [(row[0], row[1]) for row in rows]

    def texts(self) -> dict[str, list[str]]:
        """Title, questions and answers per conversation, for searching."""
        with self._db.session() as session:
            rows = session.execute(
                select(
                    ConversationRow.id,
                    ConversationRow.title,
                    ExchangeRow.question,
                    ExchangeRow.answer,
                ).join(ExchangeRow)
            ).all()
        found: dict[str, list[str]] = {}
        for conversation_id, title, question, answer in rows:
            found.setdefault(conversation_id, [title]).extend((question, answer))
        return found

    def rename(self, conversation_id: str, title: str) -> None:
        with self._db.session() as session:
            session.execute(
                update(ConversationRow)
                .where(ConversationRow.id == conversation_id)
                .values(title=title)
            )

    def delete(self, conversation_id: str) -> None:
        with self._db.session() as session:
            session.execute(delete(ConversationRow).where(ConversationRow.id == conversation_id))
        self._db.purge()

    def delete_all(self) -> int:
        with self._db.session() as session:
            count = session.scalar(select(func.count()).select_from(ConversationRow)) or 0
            session.execute(delete(ConversationRow))
        self._db.purge()
        return count

    def exchanges(self, conversation_id: str) -> list[ExchangeRow]:
        with self._db.session() as session:
            return list(
                session.scalars(
                    select(ExchangeRow)
                    .where(ExchangeRow.conversation_id == conversation_id)
                    .order_by(ExchangeRow.position)
                )
            )

    def has_exchange(self, exchange_id: str) -> bool:
        with self._db.session() as session:
            return session.get(ExchangeRow, exchange_id) is not None

    def cut_from(self, conversation_id: str, exchange_id: str) -> None:
        with self._db.session() as session:
            row = session.get(ExchangeRow, exchange_id)
            if row is None or row.conversation_id != conversation_id:
                return
            session.execute(
                delete(ExchangeRow).where(
                    ExchangeRow.conversation_id == conversation_id,
                    ExchangeRow.position >= row.position,
                )
            )

    def add_exchange(self, conversation_id: str, title: str, **fields: Any) -> None:
        """Append a question. The first one also names the conversation."""
        with self._db.session() as session:
            last = session.scalar(
                select(func.max(ExchangeRow.position)).where(
                    ExchangeRow.conversation_id == conversation_id
                )
            )
            session.add(
                ExchangeRow(
                    conversation_id=conversation_id,
                    position=0 if last is None else last + 1,
                    **fields,
                )
            )
            conversation = session.get_one(ConversationRow, conversation_id)
            conversation.title = conversation.title or title
            conversation.updated_at = utcnow()

    def update_exchange(self, exchange_id: str, **fields: Any) -> None:
        with self._db.session() as session:
            session.execute(
                update(ExchangeRow).where(ExchangeRow.id == exchange_id).values(**fields)
            )

    def stop_unfinished(self) -> None:
        """An answer cannot go on after a restart; what had arrived is kept."""
        with self._db.session() as session:
            session.execute(
                update(ExchangeRow)
                .where(ExchangeRow.status == "answering")
                .values(status="stopped")
            )
