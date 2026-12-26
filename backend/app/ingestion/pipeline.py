"""Turns one file into chunks and vectors. Holds no state and does not touch the index."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from app.database.repositories import NewChunk
from app.embeddings.base import Embedder, Vectors
from app.ingestion.chunking import Chunk, Chunker
from app.ingestion.extractors import get_extractor
from app.ingestion.types import ExtractedDocument
from app.models.settings import ChunkingSettings
from app.retrieval.index import EmbeddedDocument

ProgressCallback = Callable[[str, float], None]

# Raise when extraction or chunking changes in a way that is worth rebuilding a library for.
# 1: version 1.0. 2: positions in the original, and sentences of other languages than English.
# 3: columns and ruled tables in PDFs.
PIPELINE_VERSION = 3

# Room for special tokens, the model's instruction prefix and the heading path that is embedded
# together with the chunk. The chunker may also exceed its target by a fifth to avoid a stub.
_RESERVED_TOKENS = 32
_TAIL_ALLOWANCE = 1.2


@dataclass(slots=True)
class ProcessedDocument:
    extracted: ExtractedDocument
    embedded: EmbeddedDocument
    chunk_size: int  # what was used; the setting is lowered for models that read less
    requested: ChunkingSettings

    @property
    def token_count(self) -> int:
        return sum(chunk.token_count for chunk in self.embedded.chunks)


def effective_chunk_size(requested: int, max_tokens: int) -> int:
    """Text beyond the model's input limit would be cut off before embedding and become
    unfindable by meaning, so oversized chunk settings are lowered to fit."""
    return max(1, min(requested, int((max_tokens - _RESERVED_TOKENS) / _TAIL_ALLOWANCE)))


def split(
    extracted: ExtractedDocument, embedder: Embedder, chunking: ChunkingSettings
) -> tuple[int, list[Chunk]]:
    """The chunks and the size that was really used."""
    size = effective_chunk_size(chunking.chunk_size, embedder.max_tokens)
    overlap = min(chunking.chunk_overlap, size // 2)
    return size, Chunker(size, overlap, embedder.count_tokens).split(extracted.blocks)


def process_file(
    path: Path,
    document_id: str,
    file_type: str,
    *,
    embedder: Embedder,
    chunking: ChunkingSettings,
    batch_size: int,
    max_pdf_pages: int = 2000,
    known: Mapping[str, Vectors] | None = None,
    on_progress: ProgressCallback = lambda stage, fraction: None,
) -> ProcessedDocument:
    """``known`` holds vectors by text, so chunks that did not change are not embedded again."""
    on_progress("extracting", 0.02)
    extracted = get_extractor(file_type, max_pdf_pages).extract(path)

    on_progress("chunking", 0.15)
    size, pieces = split(extracted, embedder, chunking)
    chunks = [
        NewChunk(
            id=f"{document_id}_{piece.index:05d}",
            chunk_index=piece.index,
            page_number=piece.page_number,
            section=piece.section,
            text=piece.text,
            token_count=piece.token_count,
            metadata={"content": piece.kinds},
            positions=piece.positions.model_dump(mode="json") if piece.positions else None,
        )
        for piece in pieces
    ]

    on_progress("embedding", 0.2)
    vectors = np.empty((len(chunks), embedder.dimension), dtype=np.float32)
    # Several model batches per step: enough for length sorting to pay off, small enough to
    # report progress and to react to a shutdown request.
    step = batch_size * 4
    texts = [chunk.index_text for chunk in chunks]
    missing = []
    for position, text in enumerate(texts):
        if known and text in known:
            vectors[position] = known[text]
        else:
            missing.append(position)
    for start in range(0, len(missing), step):
        part = missing[start : start + step]
        vectors[part] = embedder.embed_documents([texts[i] for i in part], batch_size)
        on_progress("embedding", 0.2 + 0.7 * (start + len(part)) / len(missing))

    return ProcessedDocument(
        extracted, EmbeddedDocument(document_id, chunks, vectors), size, chunking
    )
