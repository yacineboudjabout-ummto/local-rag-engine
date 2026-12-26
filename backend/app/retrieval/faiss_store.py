"""FAISS implementation of the vector store.

Uses an exact inner-product index. For the corpus sizes a single machine holds (up to a few
hundred thousand chunks) exact search takes milliseconds, has no recall loss and supports
deletion, none of which holds for an HNSW or IVF index.
"""

from __future__ import annotations

import json
import logging
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import faiss
import numpy as np

from app.embeddings.base import Vectors

logger = logging.getLogger(__name__)

_FORMAT = 1


class FaissVectorStore:
    def __init__(self, directory: Path | None) -> None:
        """``None`` keeps the index in memory only."""
        self._directory = directory
        self._index: Any = None
        self._metadata: dict[str, Any] = {}

    @property
    def dimension(self) -> int | None:
        return None if self._index is None else int(self._index.d)

    @property
    def metadata(self) -> dict[str, Any]:
        return dict(self._metadata)

    def __len__(self) -> int:
        return 0 if self._index is None else int(self._index.ntotal)

    def ids(self) -> set[int]:
        if self._index is None or self._index.ntotal == 0:
            return set()
        return {int(i) for i in faiss.vector_to_array(self._index.id_map)}

    def reset(self, dimension: int, metadata: dict[str, Any]) -> None:
        self._index = faiss.IndexIDMap2(faiss.IndexFlatIP(dimension))
        self._metadata = dict(metadata)

    def add(self, ids: Sequence[int], vectors: Vectors) -> None:
        if self._index is None:
            raise RuntimeError("reset() must be called before add()")
        if vectors.ndim != 2 or vectors.shape != (len(ids), self._index.d):
            raise ValueError(
                f"expected {len(ids)} vectors of size {self._index.d}, got shape {vectors.shape}"
            )
        if len(ids):
            self._index.add_with_ids(
                np.ascontiguousarray(vectors, dtype=np.float32), np.asarray(ids, dtype=np.int64)
            )

    def remove(self, ids: Sequence[int]) -> int:
        if self._index is None or not len(ids):
            return 0
        return int(self._index.remove_ids(np.asarray(ids, dtype=np.int64)))

    def search(
        self, vector: Vectors, k: int, allowed: Sequence[int] | None = None
    ) -> list[tuple[int, float]]:
        k = min(k, len(self) if allowed is None else len(allowed))
        if k <= 0:
            return []
        query = np.asarray(vector, dtype=np.float32).reshape(1, -1)
        if query.shape[1] != self._index.d:
            raise ValueError(f"query has size {query.shape[1]}, the index expects {self._index.d}")
        if allowed is None:
            scores, ids = self._index.search(query, k)
        else:
            wanted = np.asarray(allowed, dtype=np.int64)  # has to outlive the search
            selector = faiss.IDSelectorBatch(wanted)
            parameters = faiss.SearchParameters(sel=selector)  # type: ignore[call-arg]
            scores, ids = self._index.search(query, k, params=parameters)
        return [(int(i), float(s)) for i, s in zip(ids[0], scores[0], strict=True) if i != -1]

    def get(self, ids: Sequence[int]) -> Vectors:
        if self._index is None or not len(ids):
            return np.empty((0, self.dimension or 0), dtype=np.float32)
        return np.stack([self._index.reconstruct(int(i)) for i in ids])

    # Persistence: files are written next to the target and renamed into place, so a crash
    # leaves either the old index or the new one, never half of each.

    def save(self) -> None:
        if self._directory is None or self._index is None:
            return
        self._directory.mkdir(parents=True, exist_ok=True)
        index_path, manifest_path = self._paths()
        temporary = index_path.with_name(index_path.name + ".tmp")
        faiss.write_index(self._index, str(temporary))
        manifest = {
            "format": _FORMAT,
            "dimension": self.dimension,
            "count": len(self),
            "metadata": self._metadata,
        }
        manifest_tmp = manifest_path.with_name(manifest_path.name + ".tmp")
        manifest_tmp.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
        temporary.replace(index_path)
        manifest_tmp.replace(manifest_path)

    def load(self) -> bool:
        if self._directory is None:
            return False
        index_path, manifest_path = self._paths()
        if not index_path.exists() or not manifest_path.exists():
            return False
        try:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            index = faiss.read_index(str(index_path))
        except (OSError, ValueError, RuntimeError) as error:
            logger.warning("The stored vector index is unreadable and will be rebuilt: %s", error)
            return False
        if manifest.get("format") != _FORMAT or manifest.get("dimension") != index.d:
            logger.warning("The stored vector index does not match its manifest; rebuilding it")
            return False
        self._index = index
        self._metadata = dict(manifest.get("metadata", {}))
        return True

    def _paths(self) -> tuple[Path, Path]:
        assert self._directory is not None
        return self._directory / "vectors.faiss", self._directory / "vectors.json"
