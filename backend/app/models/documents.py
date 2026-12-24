"""Document and ingestion schemas."""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, ConfigDict


class DocumentStatus(StrEnum):
    QUEUED = "queued"
    PROCESSING = "processing"
    READY = "ready"
    FAILED = "failed"


class DocumentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    filename: str
    file_type: str
    size_bytes: int
    title: str | None
    status: DocumentStatus
    stage: str | None
    progress: float
    error: str | None
    page_count: int | None
    chunk_count: int
    token_count: int
    embedding_model: str | None
    metadata: dict[str, Any]
    created_at: datetime
    updated_at: datetime
    indexed_at: datetime | None


class ChunkOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    document_id: str
    chunk_index: int
    page_number: int | None
    section: str | None
    text: str
    token_count: int
    metadata: dict[str, Any]


class ChunkPage(BaseModel):
    items: list[ChunkOut]
    total: int
    offset: int
    limit: int


class DocumentTextOut(BaseModel):
    document_id: str
    sections: list[dict[str, Any]]


class RejectedFile(BaseModel):
    filename: str
    code: str
    message: str
    existing_document_id: str | None = None


class UploadResponse(BaseModel):
    accepted: list[DocumentOut]
    rejected: list[RejectedFile]
