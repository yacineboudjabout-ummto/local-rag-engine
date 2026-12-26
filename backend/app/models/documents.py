"""Document and ingestion schemas."""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class DocumentStatus(StrEnum):
    QUEUED = "queued"
    PROCESSING = "processing"
    READY = "ready"
    FAILED = "failed"


class PdfPositions(BaseModel):
    kind: Literal["pdf"] = "pdf"
    page: int
    rects: list[tuple[float, float, float, float]] = Field(
        description="Left, top, right and bottom of every line, as shares of the displayed page"
    )


class TextRange(BaseModel):
    lines: tuple[int, int] = Field(description="First and last line in the file, from 1")
    start: int = Field(description="Offset in the text of the element on these lines")
    end: int | None = Field(description="Null means up to the end of the element")


class TextPositions(BaseModel):
    kind: Literal["text"] = "text"
    ranges: list[TextRange]


Positions = Annotated[PdfPositions | TextPositions, Field(discriminator="kind")]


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
    collections: list[str] = Field(description="Ids of the collections it belongs to")
    tags: list[str]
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
    positions: Positions | None = Field(
        None, description="Place in the original. Null if it is not known"
    )


class PreviewChunk(BaseModel):
    chunk_index: int
    page_number: int | None
    section: str | None
    text: str
    token_count: int
    positions: Positions | None


class ChunkPreview(BaseModel):
    chunk_size: int = Field(
        description="What would really be used; lower than asked for if the model reads less"
    )
    chunks: list[PreviewChunk]


class ChunkPage(BaseModel):
    items: list[ChunkOut]
    total: int
    offset: int
    limit: int


class DocumentTextOut(BaseModel):
    document_id: str
    sections: list[dict[str, Any]]


class Suggestion(BaseModel):
    """A topic that the library certainly covers, for a first question."""

    document: str = Field(description="Title of the document")
    section: str = Field(description="One of its headings")


class RejectedFile(BaseModel):
    filename: str
    code: str
    message: str
    existing_document_id: str | None = None


class UploadResponse(BaseModel):
    accepted: list[DocumentOut]
    rejected: list[RejectedFile]
