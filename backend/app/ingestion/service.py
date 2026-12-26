"""Document lifecycle: upload, background indexing, reindexing and deletion."""

from __future__ import annotations

import asyncio
import logging
import threading
import uuid
from collections.abc import AsyncIterator
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

from app.core.config import AppConfig
from app.core.errors import AppError, ConflictError, NotFoundError
from app.core.model_registry import ModelProvider
from app.core.settings_store import SettingsStore
from app.database.repositories import DocumentRepository
from app.database.tables import DocumentRow, utcnow
from app.ingestion.chunking import Chunk
from app.ingestion.extractors import get_extractor
from app.ingestion.pipeline import PIPELINE_VERSION, ProcessedDocument, process_file, split
from app.ingestion.validation import receive
from app.models.documents import DocumentStatus
from app.models.settings import ChunkingSettings, StaleReason
from app.retrieval.index import CorpusIndex

logger = logging.getLogger(__name__)

_ACTIVE = {DocumentStatus.QUEUED, DocumentStatus.PROCESSING}


class DuplicateDocumentError(ConflictError):
    code = "duplicate_document"

    def __init__(self, existing: DocumentRow) -> None:
        super().__init__(f"This file is already in the library as '{existing.filename}'.")
        self.existing_document_id = existing.id


class _ShutdownRequested(Exception):
    pass


@dataclass(slots=True)
class _Rebuild:
    """Marker for a whole-library rebuild in the job queue."""


class _Repair:
    """Marker for making lost vectors again."""


class IngestionService:
    def __init__(
        self,
        config: AppConfig,
        settings: SettingsStore,
        documents: DocumentRepository,
        index: CorpusIndex,
        models: ModelProvider,
    ) -> None:
        self._config = config
        self._settings = settings
        self._documents = documents
        self._index = index
        self._models = models
        self._queue: asyncio.Queue[str | _Rebuild | _Repair] = asyncio.Queue()
        # One worker: indexing is CPU-bound and already parallel inside PyTorch.
        self._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="ingest")
        self._stopping = threading.Event()
        self._task: asyncio.Task[None] | None = None
        self._rebuild_pending = False

    # ------------------------------------------------------------------ worker

    async def start(self) -> None:
        """Start the worker and pick up documents a previous process did not finish."""
        for leftover in self._config.documents_dir.glob(".upload-*"):
            leftover.unlink(missing_ok=True)
        if self._index.pending:
            self._queue.put_nowait(_Repair())
        for row in self._documents.with_status(*_ACTIVE):
            self._enqueue(row.id)
        self._task = asyncio.create_task(self._work(), name="ingestion-worker")

    async def stop(self) -> None:
        self._stopping.set()
        if self._task is not None:
            self._task.cancel()
            await asyncio.gather(self._task, return_exceptions=True)
        await asyncio.to_thread(self._executor.shutdown, wait=True, cancel_futures=True)

    async def wait_until_idle(self) -> None:
        await self._queue.join()

    @property
    def rebuilding(self) -> bool:
        return self._rebuild_pending

    async def _work(self) -> None:
        loop = asyncio.get_running_loop()
        while True:
            job = await self._queue.get()
            try:
                if isinstance(job, _Rebuild):
                    await loop.run_in_executor(self._executor, self._rebuild)
                elif isinstance(job, _Repair):
                    await loop.run_in_executor(self._executor, self._repair)
                else:
                    await loop.run_in_executor(self._executor, self._process, job)
            except Exception:
                logger.exception("Ingestion job failed unexpectedly")
            finally:
                if isinstance(job, _Rebuild):
                    self._rebuild_pending = False
                self._queue.task_done()

    def _enqueue(self, document_id: str) -> None:
        self._documents.update(
            document_id, status=DocumentStatus.QUEUED, stage=None, progress=0.0, error=None
        )
        self._queue.put_nowait(document_id)

    # ------------------------------------------------------------- public actions

    async def upload(self, filename: str | None, stream: AsyncIterator[bytes]) -> DocumentRow:
        temporary = self._config.documents_dir / f".upload-{uuid.uuid4().hex}"
        received = await receive(filename, stream, temporary, self._config.max_upload_bytes)
        try:
            if existing := self._documents.get_by_hash(received.sha256):
                raise DuplicateDocumentError(existing)
            # The id comes from the content, so the same corpus always gets the same chunk ids.
            document_id = f"doc_{received.sha256[:12]}"
            stored = self._config.documents_dir / f"{document_id}{received.extension}"
            temporary.replace(stored)
        finally:
            temporary.unlink(missing_ok=True)
        self._documents.create(
            id=document_id,
            filename=received.filename,
            content_hash=received.sha256,
            file_type=received.file_type,
            stored_path=stored.name,
            size_bytes=received.size_bytes,
            status=DocumentStatus.QUEUED,
            meta={},
        )
        self._queue.put_nowait(document_id)
        return self.require(document_id)

    async def add_examples(self) -> list[DocumentRow]:
        """Copy the example library in. Files that are already there are left alone."""
        folder = self._config.examples_dir / "documents"
        added = []
        for path in sorted(folder.iterdir()) if folder.is_dir() else []:

            async def content(source: Path = path) -> AsyncIterator[bytes]:
                yield await asyncio.to_thread(source.read_bytes)

            try:
                added.append(await self.upload(path.name, content()))
            except DuplicateDocumentError:
                continue
        return added

    def reindex(self, document_id: str) -> DocumentRow:
        row = self.require(document_id)
        if row.status in _ACTIVE:
            raise ConflictError("This document is already being indexed.")
        self._enqueue(document_id)
        return self.require(document_id)

    def rebuild(self) -> int:
        """Reprocess every document with the saved chunking and embedding settings."""
        rows = self._documents.list_all()
        if not rows:
            raise ConflictError("There are no documents to rebuild.")
        if self._rebuild_pending or any(row.status in _ACTIVE for row in rows):
            raise ConflictError("Wait for the current indexing to finish, then rebuild.")
        self._rebuild_pending = True
        for row in rows:
            self._documents.update(row.id, status=DocumentStatus.QUEUED, stage=None, progress=0.0)
        self._queue.put_nowait(_Rebuild())
        return len(rows)

    def stale(self) -> tuple[list[StaleReason], int]:
        """Why documents would look different if they were indexed again now, and how many."""
        settings = self._settings.current
        reasons: set[StaleReason] = set()
        affected = 0
        for model, build in self._documents.builds():
            found: set[StaleReason] = set()
            if model != settings.embedding.model:
                found.add("embedding_model")
            if build.get("pipeline", 1) < PIPELINE_VERSION:
                found.add("pipeline")
            size, overlap = build.get("chunk_size"), build.get("chunk_overlap")
            # 1.0 did not record the overlap, so nothing can be said about it.
            if size != settings.chunking.chunk_size or (
                overlap is not None and overlap != settings.chunking.chunk_overlap
            ):
                found.add("chunking")
            reasons |= found
            affected += bool(found)
        return sorted(reasons), affected

    def delete(self, document_id: str) -> None:
        row = self.require(document_id)
        if row.status == DocumentStatus.PROCESSING or self._rebuild_pending:
            raise ConflictError("This document is being indexed. Delete it when that is done.")
        row_ids = self._index.chunks.row_ids(document_id)
        self._documents.delete(document_id)
        self._index.forget(row_ids)
        self.path_of(row).unlink(missing_ok=True)

    def require(self, document_id: str) -> DocumentRow:
        row = self._documents.get(document_id)
        if row is None:
            raise NotFoundError("No document with this id exists.")
        return row

    def preview(self, document_id: str, chunking: ChunkingSettings) -> tuple[int, list[Chunk]]:
        """How a document would be split with other settings. Blocking, and changes nothing."""
        row, path = self.original(document_id)
        extracted = get_extractor(row.file_type, self._config.max_pdf_pages).extract(path)
        model = self._index.embedding_model or self._settings.current.embedding.model
        return split(extracted, self._models.embedder(model), chunking)

    def original(self, document_id: str) -> tuple[DocumentRow, Path]:
        """The stored file. Its path comes from the database, never from the request."""
        row = self.require(document_id)
        path = self.path_of(row)
        if not path.is_file():
            raise ConflictError(
                "The stored file is missing. Delete this document and upload it again."
            )
        return row, path

    def path_of(self, row: DocumentRow) -> Path:
        return self._config.documents_dir / Path(row.stored_path).name

    # ------------------------------------------------------------ worker thread

    def _repair(self) -> None:
        def stop_if_asked() -> None:
            if self._stopping.is_set():
                raise _ShutdownRequested

        try:
            self._index.repair(on_progress=stop_if_asked)
        except _ShutdownRequested:
            return  # what is done is saved, the next start goes on

    def _process(self, document_id: str) -> None:
        row = self._documents.get(document_id)
        if row is None:  # deleted while it was waiting
            return
        try:
            settings = self._settings.current
            # New documents join the existing vector space until the library is rebuilt.
            model = self._index.embedding_model or settings.embedding.model
            processed = self._run_pipeline(row, model)
            self._report(document_id, "indexing", 0.95)
            self._index.replace_document(processed.embedded, model)
            self._mark_ready(document_id, processed, model)
        except _ShutdownRequested:
            self._documents.update(document_id, status=DocumentStatus.QUEUED, stage=None)
        except AppError as error:
            logger.warning("Could not index %s: %s", document_id, error.message)
            self._mark_failed(row, error.message)
        except Exception:
            logger.exception("Indexing %s failed", document_id)
            self._mark_failed(row, "An unexpected error occurred. The server log has details.")

    def _rebuild(self) -> None:
        """Prepare everything first and swap at the end, so searches keep working on the old
        index throughout and a failure leaves it untouched."""
        settings = self._settings.current
        model = settings.embedding.model
        rows = self._documents.list_all()
        finished: list[tuple[DocumentRow, ProcessedDocument]] = []
        failures: list[tuple[DocumentRow, str]] = []
        try:
            for row in rows:
                try:
                    finished.append((row, self._run_pipeline(row, model)))
                except AppError as error:
                    if error.code == "model_unavailable":
                        raise
                    failures.append((row, error.message))
            self._index.replace_all([p.embedded for _, p in finished], model)
        except _ShutdownRequested:
            return  # still marked as queued, so the next start indexes them again
        except Exception as error:
            logger.exception("Rebuilding the index failed")
            reason = error.message if isinstance(error, AppError) else "The rebuild failed."
            for row in rows:
                self._mark_failed(row, reason)
            return
        for row, processed in finished:
            self._mark_ready(row.id, processed, model)
        for row, reason in failures:
            self._mark_failed(row, reason)

    def _run_pipeline(self, row: DocumentRow, model: str) -> ProcessedDocument:
        settings = self._settings.current
        self._report(row.id, "loading model", 0.01)
        return process_file(
            self.path_of(row),
            row.id,
            row.file_type,
            embedder=self._models.embedder(model),
            chunking=settings.chunking,
            batch_size=settings.embedding.batch_size,
            max_pdf_pages=self._config.max_pdf_pages,
            known=self._index.known_vectors(row.id, model),
            on_progress=lambda stage, fraction: self._report(row.id, stage, fraction),
        )

    def _report(self, document_id: str, stage: str, progress: float) -> None:
        if self._stopping.is_set():
            raise _ShutdownRequested
        self._documents.update(
            document_id, status=DocumentStatus.PROCESSING, stage=stage, progress=round(progress, 3)
        )

    def _mark_ready(self, document_id: str, processed: ProcessedDocument, model: str) -> None:
        extracted = processed.extracted
        self._documents.update(
            document_id,
            status=DocumentStatus.READY,
            stage=None,
            progress=1.0,
            error=None,
            title=extracted.title,
            page_count=extracted.page_count,
            chunk_count=len(processed.embedded.chunks),
            token_count=processed.token_count,
            embedding_model=model,
            build={
                "chunk_size": processed.requested.chunk_size,
                "chunk_overlap": processed.requested.chunk_overlap,
                "pipeline": PIPELINE_VERSION,
            },
            meta={
                **extracted.metadata,
                "characters": extracted.character_count,
                "chunk_size": processed.chunk_size,
            },
            indexed_at=utcnow(),
        )

    def _mark_failed(self, row: DocumentRow, reason: str) -> None:
        """A document that was searchable before stays searchable with its previous chunks."""
        still_indexed = bool(self._index.chunks.row_ids(row.id))
        self._documents.update(
            row.id,
            status=DocumentStatus.READY if still_indexed else DocumentStatus.FAILED,
            stage=None,
            progress=1.0 if still_indexed else 0.0,
            error=f"Reindexing failed, so the previous version is still used. {reason}"
            if still_indexed
            else reason,
        )
