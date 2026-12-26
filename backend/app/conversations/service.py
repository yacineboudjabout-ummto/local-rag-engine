"""Conversations are stored only if the user has chosen it, and one by one: a question that is
sent without a conversation never reaches the disk."""

from __future__ import annotations

import logging
import sqlite3
import uuid
from collections.abc import AsyncIterator
from contextlib import closing
from typing import Any

from app.core.errors import ConflictError, NotFoundError
from app.core.settings_store import SettingsStore
from app.database.conversation_repository import ConversationRepository
from app.database.migrations import backups_folder
from app.database.tables import ConversationRow, ExchangeRow
from app.models.chat import (
    ChatEvent,
    ChatRequest,
    ChatTurn,
    DoneEvent,
    ErrorEvent,
    QueryEvent,
    SourcesEvent,
    TokenEvent,
)
from app.models.conversations import (
    ConversationOut,
    ConversationSummary,
    DeletedConversations,
    ExchangeDetails,
    ExchangeFailure,
    ExchangeOut,
)
from app.models.retrieval import Scope, Strategy
from app.retrieval.text import fold

logger = logging.getLogger(__name__)

_HISTORY_EXCHANGES = 3
_TITLE_LENGTH = 90


class ConversationService:
    def __init__(self, repository: ConversationRepository, settings: SettingsStore) -> None:
        self._repository = repository
        self._settings = settings

    def recover(self) -> None:
        self._repository.stop_unfinished()

    # ------------------------------------------------------------------ manage

    def create(self, scope: Scope | None) -> ConversationSummary:
        if not self._settings.current.privacy.store_conversations:
            raise ConflictError(
                "Conversations are not kept. Turn this on in Settings, or ask without keeping."
            )
        conversation_id = uuid.uuid4().hex
        self._repository.create(conversation_id, scope.model_dump() if scope else None)
        return _summary(self._require(conversation_id), 0)

    def find(self, query: str | None) -> list[ConversationSummary]:
        rows = self._repository.list_all()
        if query and (words := fold(query).split()):
            texts = self._repository.texts()
            rows = [
                (row, count)
                for row, count in rows
                if all(word in fold("\n".join(texts.get(row.id, []))) for word in words)
            ]
        return [_summary(row, count) for row, count in rows]

    def get(self, conversation_id: str) -> ConversationOut:
        row = self._require(conversation_id)
        exchanges = [_exchange(e) for e in self._repository.exchanges(conversation_id)]
        summary = _summary(row, len(exchanges))
        return ConversationOut(**summary.model_dump(), exchanges=exchanges)

    def rename(self, conversation_id: str, title: str) -> ConversationSummary:
        self._require(conversation_id)
        self._repository.rename(conversation_id, title)
        count = len(self._repository.exchanges(conversation_id))
        return _summary(self._require(conversation_id), count)

    def delete(self, conversation_id: str) -> None:
        self._require(conversation_id)
        self._repository.delete(conversation_id)

    def delete_all(self, library: Any) -> DeletedConversations:
        """Also removes backups of the library that contain conversations; otherwise "everything"
        would not be true."""
        count = self._repository.delete_all()
        backups = 0
        for path in sorted(backups_folder(library).glob("*.db")):
            try:
                with closing(sqlite3.connect(f"file:{path}?mode=ro", uri=True)) as connection:
                    kept = connection.execute("SELECT count(*) FROM conversations").fetchone()[0]
            except sqlite3.Error:  # from 1.0, which had no conversations
                continue
            if kept:
                path.unlink()
                backups += 1
        return DeletedConversations(conversations=count, backups=backups)

    # ------------------------------------------------------------------ record

    def history(self, conversation_id: str) -> list[ChatTurn]:
        finished = [
            e
            for e in self._repository.exchanges(conversation_id)
            if e.status == "done" and e.answer
        ]
        return [
            turn
            for e in finished[-_HISTORY_EXCHANGES:]
            for turn in (
                ChatTurn(role="user", content=e.question),
                ChatTurn(role="assistant", content=e.answer[:20_000]),
            )
        ]

    def prepare(self, request: ChatRequest) -> list[ChatTurn]:
        """Check the conversation, make room for an edited question and return the history."""
        assert request.conversation_id is not None
        self._require(request.conversation_id)
        if request.replace_from:
            self._repository.cut_from(request.conversation_id, request.replace_from)
        if request.exchange_id and self._repository.has_exchange(request.exchange_id):
            raise ConflictError("This question was already sent.")
        return self.history(request.conversation_id)

    async def record(
        self, request: ChatRequest, strategy: Strategy, events: AsyncIterator[ChatEvent]
    ) -> AsyncIterator[ChatEvent]:
        """Pass the events on and keep what they say. Whatever ends the stream, the exchange is
        left in a state that tells how far it came."""
        assert request.conversation_id is not None
        exchange_id = request.exchange_id or uuid.uuid4().hex
        question = " ".join(request.question.split())
        self._repository.add_exchange(
            request.conversation_id,
            title=question if len(question) <= _TITLE_LENGTH else f"{question[:_TITLE_LENGTH]}…",
            id=exchange_id,
            question=request.question.strip(),
            status="answering",
            strategy=strategy.value,
        )
        details = ExchangeDetails()
        fields: dict[str, Any] = {"status": "stopped", "answer": ""}
        try:
            async for event in events:
                if isinstance(event, QueryEvent):
                    details.query = event.query
                elif isinstance(event, SourcesEvent):
                    fields["sources"] = [s.model_dump(mode="json") for s in event.sources]
                    fields["strategy"] = event.strategy.value
                    details.timings_ms = event.timings_ms
                    details.retrieval_ms = event.retrieval_ms
                elif isinstance(event, TokenEvent):
                    fields["answer"] += event.text
                elif isinstance(event, DoneEvent):
                    fields.update(status="done", answer=event.answer)
                    details = details.model_copy(
                        update=event.model_dump(include=set(ExchangeDetails.model_fields))
                    )
                elif isinstance(event, ErrorEvent):
                    fields["status"] = "error"
                    details.error = ExchangeFailure(code=event.code, message=event.message)
                yield event
        finally:
            self._repository.update_exchange(
                exchange_id, **fields, details=details.model_dump(mode="json")
            )

    def _require(self, conversation_id: str) -> ConversationRow:
        row = self._repository.get(conversation_id)
        if row is None:
            raise NotFoundError("This conversation does not exist any more.")
        return row


def _summary(row: ConversationRow, questions: int) -> ConversationSummary:
    return ConversationSummary(
        id=row.id,
        title=row.title,
        questions=questions,
        scope=Scope.model_validate(row.scope) if row.scope else None,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


def _exchange(row: ExchangeRow) -> ExchangeOut:
    return ExchangeOut.model_validate(
        {
            **row.details,
            "id": row.id,
            "question": row.question,
            "status": row.status,
            "answer": row.answer,
            "strategy": row.strategy,
            "sources": row.sources,
            "created_at": row.created_at,
        }
    )
