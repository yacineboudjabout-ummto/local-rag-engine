"""Loads models once and shares them between requests, jobs and benchmarks."""

from __future__ import annotations

import logging
import threading
import time
from collections import OrderedDict
from collections.abc import Callable
from pathlib import Path
from typing import Any, Protocol, TypeVar

from app.core.errors import ModelUnavailableError
from app.embeddings.base import Embedder
from app.embeddings.device import configure_threads, resolve_device
from app.reranking.base import Reranker

logger = logging.getLogger(__name__)
T = TypeVar("T")

# The active model plus the previous one, which keeps serving queries during a rebuild.
_KEEP = 2


class ModelProvider(Protocol):
    def embedder(self, name: str) -> Embedder: ...

    def reranker(self, name: str) -> Reranker: ...


class ModelRegistry:
    def __init__(self, device: str = "auto", cpu_threads: int = 0, offline: bool = False) -> None:
        self._requested_device = device
        self._cpu_threads = cpu_threads
        self._offline = offline
        self._device: str | None = None
        self._lock = threading.Lock()
        self._embedders: OrderedDict[str, Embedder] = OrderedDict()
        self._rerankers: OrderedDict[str, Reranker] = OrderedDict()

    @property
    def device(self) -> str:
        if self._device is None:
            configure_threads(self._cpu_threads)
            self._device = resolve_device(self._requested_device)
        return self._device

    @property
    def known_device(self) -> str:
        """Like ``device``, but without loading PyTorch only to find out."""
        return self._device or self._requested_device

    def loaded(self) -> dict[str, list[str]]:
        return {"embedders": list(self._embedders), "rerankers": list(self._rerankers)}

    def embedder(self, name: str) -> Embedder:
        return self._get(self._embedders, name, self._load_embedder)

    def reranker(self, name: str) -> Reranker:
        return self._get(self._rerankers, name, self._load_reranker)

    @staticmethod
    def cached(name: str) -> bool:
        """Whether the model can be loaded without a download."""
        from huggingface_hub import try_to_load_from_cache

        if Path(name).is_dir():
            return True
        try:
            return isinstance(try_to_load_from_cache(name, "config.json"), str)
        except ValueError:  # not a valid repository name
            return False

    def close(self) -> None:
        with self._lock:
            self._embedders.clear()
            self._rerankers.clear()

    def _get(self, cache: OrderedDict[str, T], name: str, load: Callable[[str], T]) -> T:
        # Holding the lock while loading makes concurrent first requests wait for one load.
        with self._lock:
            if name in cache:
                cache.move_to_end(name)
                return cache[name]
            started = time.perf_counter()
            cache[name] = load(name)
            logger.info(
                "Loaded %s on %s in %.1fs", name, self.device, time.perf_counter() - started
            )
            while len(cache) > _KEEP:
                cache.popitem(last=False)
            return cache[name]

    def _load_embedder(self, name: str) -> Embedder:
        from sentence_transformers import SentenceTransformer

        from app.embeddings.sentence_transformer import SentenceTransformerEmbedder

        return SentenceTransformerEmbedder(self._load(SentenceTransformer, name), name)

    def _load_reranker(self, name: str) -> Reranker:
        from sentence_transformers import CrossEncoder

        from app.reranking.cross_encoder import CrossEncoderReranker

        return CrossEncoderReranker(self._load(CrossEncoder, name), name)

    def _load(self, factory: Callable[..., Any], name: str) -> Any:
        """Use the local cache without touching the network; download only if it is missing."""
        try:
            return factory(name, device=self.device, local_files_only=True)
        except Exception as local_error:
            if self._offline:
                raise ModelUnavailableError(
                    f"The model '{name}' is not cached and downloads are disabled "
                    "(RAG_MODELS_OFFLINE=true)."
                ) from local_error
        logger.info("Downloading %s from the Hugging Face Hub", name)
        try:
            return factory(name, device=self.device)
        except Exception as error:
            raise ModelUnavailableError(
                f"The model '{name}' could not be loaded. Check the name and your connection.",
                details=str(error)[:500],
            ) from error
