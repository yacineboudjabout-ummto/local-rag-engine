"""Vector store interface.

Retrieval code depends on this protocol only. To add Qdrant, implement these methods with
``qdrant-client`` (integer point ids map directly to ``ids``) and return the new class from
``create_vector_store``.
"""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path
from typing import Any, Protocol

from app.embeddings.base import Vectors


class VectorStore(Protocol):
    @property
    def dimension(self) -> int | None:
        """``None`` until the first vectors are added."""
        ...

    @property
    def metadata(self) -> dict[str, Any]:
        """Persisted with the vectors; records which embedding model produced them."""
        ...

    def __len__(self) -> int: ...

    def ids(self) -> set[int]: ...

    def reset(self, dimension: int, metadata: dict[str, Any]) -> None: ...

    def add(self, ids: Sequence[int], vectors: Vectors) -> None: ...

    def remove(self, ids: Sequence[int]) -> int: ...

    def search(
        self, vector: Vectors, k: int, allowed: Sequence[int] | None = None
    ) -> list[tuple[int, float]]:
        """The ``k`` nearest ids with their similarity, best first. With ``allowed``, the nearest
        among these ids; filtering afterwards could leave nothing."""
        ...

    def get(self, ids: Sequence[int]) -> Vectors:
        """Stored vectors in the order of ``ids``, all of which must exist."""
        ...

    def save(self) -> None: ...

    def load(self) -> bool:
        """Restore persisted vectors. Returns False when there is nothing usable."""
        ...


def create_vector_store(directory: Path | None) -> VectorStore:
    from app.retrieval.faiss_store import FaissVectorStore

    return FaissVectorStore(directory)
