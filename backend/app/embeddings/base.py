"""Embedding interface used by indexing and retrieval."""

from __future__ import annotations

from typing import Protocol

import numpy as np
from numpy.typing import NDArray

Vectors = NDArray[np.float32]


class Embedder(Protocol):
    """Vectors are L2-normalised, so an inner product is a cosine similarity."""

    @property
    def model_name(self) -> str: ...

    @property
    def dimension(self) -> int: ...

    @property
    def max_tokens(self) -> int: ...

    def embed_documents(self, texts: list[str], batch_size: int = 32) -> Vectors: ...

    def embed_query(self, text: str, *, use_cache: bool = True) -> Vectors: ...

    def count_tokens(self, texts: list[str]) -> list[int]: ...
