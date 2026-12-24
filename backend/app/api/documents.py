"""Document endpoints."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from typing import Annotated, Any

from fastapi import APIRouter, File, Query, Response, UploadFile

from app.api.dependencies import Services
from app.api.errors import ErrorResponse
from app.core.errors import AppError, ConflictError, InvalidInputError
from app.database.tables import ChunkRow, DocumentRow
from app.ingestion.extractors import get_extractor
from app.ingestion.service import DuplicateDocumentError
from app.models.documents import (
    ChunkOut,
    ChunkPage,
    DocumentOut,
    DocumentTextOut,
    RejectedFile,
    UploadResponse,
)

router = APIRouter(prefix="/api/documents", tags=["documents"])


def to_document(row: DocumentRow) -> DocumentOut:
    fields = {name: getattr(row, name) for name in DocumentOut.model_fields if name != "metadata"}
    return DocumentOut(**fields, metadata=row.meta)


def to_chunk(row: ChunkRow) -> ChunkOut:
    fields = {name: getattr(row, name) for name in ChunkOut.model_fields if name != "metadata"}
    return ChunkOut(**fields, metadata=row.meta)


async def _read(file: UploadFile) -> AsyncIterator[bytes]:
    while block := await file.read(1024 * 1024):
        yield block


@router.post(
    "/upload",
    status_code=202,
    responses={code: {"model": ErrorResponse} for code in (409, 413, 415, 422)},
)
async def upload_documents(
    services: Services, files: Annotated[list[UploadFile], File(description="PDF or Markdown")]
) -> UploadResponse:
    """Store files and queue them for indexing. Poll `GET /api/documents` for progress.

    Files are judged one by one. If none is accepted, the response is an error instead.
    """
    limit = services.config.max_files_per_upload
    if len(files) > limit:
        raise InvalidInputError(f"Upload at most {limit} files at a time.")
    accepted: list[DocumentOut] = []
    rejected: list[RejectedFile] = []
    first_error: AppError | None = None
    for file in files:
        try:
            accepted.append(
                to_document(await services.ingestion.upload(file.filename, _read(file)))
            )
        except AppError as error:
            first_error = first_error or error
            existing = (
                error.existing_document_id if isinstance(error, DuplicateDocumentError) else None
            )
            rejected.append(
                RejectedFile(
                    filename=file.filename or "unnamed file",
                    code=error.code,
                    message=error.message,
                    existing_document_id=existing,
                )
            )
    if not accepted and first_error is not None:
        first_error.details = {"rejected": [item.model_dump() for item in rejected]}
        raise first_error
    return UploadResponse(accepted=accepted, rejected=rejected)


@router.get("")
def list_documents(services: Services) -> list[DocumentOut]:
    return [to_document(row) for row in services.documents.list_all()]


@router.get("/{document_id}", responses={404: {"model": ErrorResponse}})
def get_document(document_id: str, services: Services) -> DocumentOut:
    return to_document(services.ingestion.require(document_id))


@router.delete(
    "/{document_id}",
    status_code=204,
    responses={code: {"model": ErrorResponse} for code in (404, 409)},
)
async def delete_document(document_id: str, services: Services) -> Response:
    """Remove the file, its chunks and its index entries."""
    await asyncio.to_thread(services.ingestion.delete, document_id)
    return Response(status_code=204)


@router.post(
    "/{document_id}/reindex",
    status_code=202,
    responses={code: {"model": ErrorResponse} for code in (404, 409)},
)
async def reindex_document(document_id: str, services: Services) -> DocumentOut:
    """Extract, chunk and embed the stored file again with the current chunking settings."""
    return to_document(services.ingestion.reindex(document_id))


@router.get("/{document_id}/chunks", responses={404: {"model": ErrorResponse}})
def list_chunks(
    document_id: str,
    services: Services,
    offset: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> ChunkPage:
    services.ingestion.require(document_id)
    rows, total = services.chunks.page(document_id, offset, limit)
    return ChunkPage(items=[to_chunk(r) for r in rows], total=total, offset=offset, limit=limit)


@router.get("/{document_id}/text", responses={404: {"model": ErrorResponse}})
def get_document_text(document_id: str, services: Services) -> DocumentTextOut:
    """The cleaned text as extracted, before chunking."""
    row = services.ingestion.require(document_id)
    path = services.ingestion.path_of(row)
    if not path.is_file():
        raise ConflictError("The stored file is missing. Delete this document and upload it again.")
    extracted = get_extractor(row.file_type, services.config.max_pdf_pages).extract(path)
    sections: list[dict[str, Any]] = [
        {
            "page_number": block.page_number,
            "section": " > ".join(block.heading_path) or None,
            "kind": block.kind.value,
            "text": block.text,
        }
        for block in extracted.blocks
    ]
    return DocumentTextOut(document_id=document_id, sections=sections)
