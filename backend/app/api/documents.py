"""Document endpoints."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator, Sequence
from typing import Annotated, Any

from fastapi import APIRouter, File, Query, Response, UploadFile
from fastapi.responses import FileResponse, PlainTextResponse

from app.api.dependencies import Services
from app.api.errors import ErrorResponse
from app.core.container import Container
from app.core.errors import AppError, InvalidInputError, NotFoundError
from app.database.tables import ChunkRow, DocumentRow
from app.ingestion.convert import to_markdown
from app.ingestion.extractors import get_extractor
from app.ingestion.service import DuplicateDocumentError
from app.models.collections import OrganizeRequest
from app.models.documents import (
    ChunkOut,
    ChunkPage,
    ChunkPreview,
    DocumentOut,
    DocumentTextOut,
    PreviewChunk,
    RejectedFile,
    UploadResponse,
)
from app.models.settings import ChunkingSettings

_UNTRUSTED = {
    "Content-Security-Policy": "sandbox; default-src 'none'",
    "Cache-Control": "no-store",
}

router = APIRouter(prefix="/api/documents", tags=["documents"])


_COMPUTED = {"metadata", "collections", "tags"}


def to_document(row: DocumentRow, services: Container) -> DocumentOut:
    return to_documents([row], services)[0]


def to_documents(rows: Sequence[DocumentRow], services: Container) -> list[DocumentOut]:
    names = [name for name in DocumentOut.model_fields if name not in _COMPUTED]
    collections = services.collections.by_document()
    return [
        DocumentOut(
            **{name: getattr(row, name) for name in names},
            metadata=row.meta,
            collections=sorted(collections.get(row.id, [])),
            tags=row.tags or [],
        )
        for row in rows
    ]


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
            row = await services.ingestion.upload(file.filename, _read(file))
            accepted.append(to_document(row, services))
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
    return to_documents(services.documents.list_all(), services)


@router.post("/examples", status_code=202)
async def add_example_documents(services: Services) -> UploadResponse:
    """Add the documents of a fictional company to try the application with."""
    rows = await services.ingestion.add_examples()
    return UploadResponse(accepted=to_documents(rows, services), rejected=[])


@router.post("/organize", status_code=204, responses={404: {"model": ErrorResponse}})
def organize_documents(change: OrganizeRequest, services: Services) -> Response:
    """Add or remove collections and tags of several documents. All of it happens or nothing."""
    for document_id in change.document_ids:
        services.ingestion.require(document_id)
    known = {row.id for row, _ in services.collections.list_all()}
    if not known.issuperset(change.add_collections):
        raise NotFoundError("This collection does not exist any more.")
    services.collections.organize(
        change.document_ids,
        add=change.add_collections,
        remove=change.remove_collections,
        add_tags=[" ".join(tag.split()) for tag in change.add_tags],
        remove_tags=change.remove_tags,
    )
    return Response(status_code=204)


@router.get("/{document_id}", responses={404: {"model": ErrorResponse}})
def get_document(document_id: str, services: Services) -> DocumentOut:
    return to_document(services.ingestion.require(document_id), services)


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
    return to_document(services.ingestion.reindex(document_id), services)


@router.post(
    "/{document_id}/preview",
    responses={code: {"model": ErrorResponse} for code in (404, 409, 422, 503)},
)
async def preview_chunks(
    document_id: str, chunking: ChunkingSettings, services: Services
) -> ChunkPreview:
    """Where the boundaries would be with other settings. Nothing is stored or embedded."""
    size, chunks = await asyncio.to_thread(services.ingestion.preview, document_id, chunking)
    return ChunkPreview(
        chunk_size=size,
        chunks=[
            PreviewChunk(
                chunk_index=chunk.index,
                page_number=chunk.page_number,
                section=chunk.section,
                text=chunk.text,
                token_count=chunk.token_count,
                positions=chunk.positions,
            )
            for chunk in chunks
        ],
    )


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


@router.get(
    "/{document_id}/original",
    response_class=FileResponse,
    responses={code: {"model": ErrorResponse} for code in (404, 409)},
)
def get_original(document_id: str, services: Services, download: bool = False) -> FileResponse:
    """The file as it was uploaded.

    Uploaded files are not trusted. Only a PDF keeps its type; everything else is sent as plain
    text, and the sandbox takes away scripts and this origin even if a browser guesses otherwise.
    """
    row, path = services.ingestion.original(document_id)
    return FileResponse(
        path,
        media_type="application/pdf" if row.file_type == "pdf" else "text/plain; charset=utf-8",
        filename=row.filename,
        content_disposition_type="attachment" if download else "inline",
        headers=_UNTRUSTED,
    )


@router.get(
    "/{document_id}/reading",
    response_class=PlainTextResponse,
    responses={code: {"model": ErrorResponse} for code in (404, 409, 422)},
)
def get_reading_text(document_id: str, services: Services) -> PlainTextResponse:
    """The Markdown that the positions of the chunks refer to: the file itself, or what a Word,
    HTML, text or CSV file was converted to."""
    row, path = services.ingestion.original(document_id)
    if row.file_type == "pdf":
        raise InvalidInputError("A PDF is shown page by page. Use its original file.")
    text = (
        path.read_text("utf-8-sig")
        if row.file_type == "markdown"
        else to_markdown(row.file_type, path)
    )
    return PlainTextResponse(text, headers=_UNTRUSTED)


@router.get("/{document_id}/text", responses={404: {"model": ErrorResponse}})
def get_document_text(document_id: str, services: Services) -> DocumentTextOut:
    """The cleaned text as extracted, before chunking."""
    row, path = services.ingestion.original(document_id)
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
