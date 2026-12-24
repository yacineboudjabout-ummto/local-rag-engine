"""Turns one file into chunks and vectors. Holds no state and does not touch the index."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from app.database.repositories import NewChunk
from app.embeddings.base import Embedder
from app.ingestion.chunking import Chunker
from app.ingestion.extractors import get_extractor
from app.ingestion.types import ExtractedDocument
from app.models.settings import ChunkingSettings
from app.retrieval.index import EmbeddedDocument

ProgressCallback = Callable[[str, float], None]

# Room for special tokens, the model's instruction prefix and the heading path that is embedded
# together with the chunk. The chunker may also exceed its target by a fifth to avoid a stub.
_RESERVED_TOKENS = 32
_TAIL_ALLOWANCE = 1.2


@dataclass(slots=True)
class ProcessedDocument:
    extracted: ExtractedDocument
    embedded: EmbeddedDocument
    chunk_size: int

    @property
    def token_count(self) -> int:
        return sum(chunk.token_count for chunk in self.embedded.chunks)


def effective_chunk_size(requested: int, max_tokens: int) -> int:
    """Text beyond the model's input limit would be cut off before embedding and become
    unfindable by meaning, so oversized chunk settings are lowered to fit."""
    return max(1, min(requested, int((max_tokens - _RESERVED_TOKENS) / _TAIL_ALLOWANCE)))


def process_file(
    path: Path,
    document_id: str,
    file_type: str,
    *,
    embedder: Embedder,
    chunking: ChunkingSettings,
    batch_size: int,
    max_pdf_pages: int = 2000,
    on_progress: ProgressCallback = lambda stage, fraction: None,
) -> ProcessedDocument:
    on_progress("extracting", 0.02)
    extracted = get_extractor(file_type, max_pdf_pages).extract(path)

    on_progress("chunking", 0.15)
    size = effective_chunk_size(chunking.chunk_size, embedder.max_tokens)
    overlap = min(chunking.chunk_overlap, size // 2)
    pieces = Chunker(size, overlap, embedder.count_tokens).split(extracted.blocks)
    chunks = [
        NewChunk(
            id=f"{document_id}_{piece.index:05d}",
            chunk_index=piece.index,
            page_number=piece.page_number,
            section=piece.section,
            text=piece.text,
            token_count=piece.token_count,
            metadata={"content": piece.kinds},
        )
        for piece in pieces
    ]

    on_progress("embedding", 0.2)
    vectors = np.empty((len(chunks), embedder.dimension), dtype=np.float32)
    # Several model batches per step: enough for length sorting to pay off, small enough to
    # report progress and to react to a shutdown request.
    step = batch_size * 4
    for start in range(0, len(chunks), step):
        part = chunks[start : start + step]
        vectors[start : start + len(part)] = embedder.embed_documents(
            [chunk.index_text for chunk in part], batch_size
        )
        on_progress("embedding", 0.2 + 0.7 * (start + len(part)) / len(chunks))

    return ProcessedDocument(extracted, EmbeddedDocument(document_id, chunks, vectors), size)
