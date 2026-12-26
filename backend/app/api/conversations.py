"""Stored conversations. Empty unless the user has chosen to keep them."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Query, Response

from app.api.dependencies import Services
from app.api.errors import ErrorResponse
from app.conversations.export import to_markdown
from app.models.conversations import (
    ConversationChange,
    ConversationIn,
    ConversationOut,
    ConversationSummary,
    DeletedConversations,
)

router = APIRouter(prefix="/api/conversations", tags=["conversations"])


@router.get("")
def list_conversations(
    services: Services, query: Annotated[str | None, Query(max_length=200)] = None
) -> list[ConversationSummary]:
    """The latest first. ``query`` looks for all its words in titles, questions and answers."""
    return services.conversations.find(query)


@router.post("", status_code=201, responses={409: {"model": ErrorResponse}})
def create_conversation(body: ConversationIn, services: Services) -> ConversationSummary:
    return services.conversations.create(body.scope)


@router.delete("")
def delete_all_conversations(services: Services) -> DeletedConversations:
    """Removes every conversation, also from backups of the library, and overwrites the text."""
    return services.conversations.delete_all(services.config.database_path)


@router.get("/{conversation_id}", responses={404: {"model": ErrorResponse}})
def get_conversation(conversation_id: str, services: Services) -> ConversationOut:
    return services.conversations.get(conversation_id)


@router.patch("/{conversation_id}", responses={404: {"model": ErrorResponse}})
def rename_conversation(
    conversation_id: str, body: ConversationChange, services: Services
) -> ConversationSummary:
    return services.conversations.rename(conversation_id, body.title)


@router.delete("/{conversation_id}", status_code=204, responses={404: {"model": ErrorResponse}})
def delete_conversation(conversation_id: str, services: Services) -> Response:
    services.conversations.delete(conversation_id)
    return Response(status_code=204)


@router.get(
    "/{conversation_id}/export",
    response_class=Response,
    responses={404: {"model": ErrorResponse}, 200: {"content": {"text/markdown": {}}}},
)
def export_conversation(conversation_id: str, services: Services) -> Response:
    """Markdown with the cited passages in full."""
    text = to_markdown(services.conversations.get(conversation_id))
    return Response(
        text,
        media_type="text/markdown; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="conversation.md"'},
    )
