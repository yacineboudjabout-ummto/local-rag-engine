"""Sentence-Transformers implementation of :class:`Embedder`."""

from __future__ import annotations

import threading
from collections import OrderedDict
from typing import Any

import numpy as np

from app.embeddings.base import Vectors

# Some retrieval models were trained with an instruction in front of the text and lose accuracy
# without it. Models that ship their own prompts take precedence over this table.
_PREFIXES: tuple[tuple[str, str, str], ...] = (
    ("bge-small-en", "Represent this sentence for searching relevant passages: ", ""),
    ("bge-base-en", "Represent this sentence for searching relevant passages: ", ""),
    ("bge-large-en", "Represent this sentence for searching relevant passages: ", ""),
    ("e5-", "query: ", "passage: "),
)


def prefixes_for(model_name: str, prompts: dict[str, str] | None = None) -> tuple[str, str]:
    prompts = prompts or {}
    query = prompts.get("query") or ""
    document = prompts.get("document") or prompts.get("passage") or ""
    if query or document:
        return query, document
    short_name = model_name.rsplit("/", 1)[-1].lower()
    for marker, query_prefix, document_prefix in _PREFIXES:
        if marker in short_name:
            return query_prefix, document_prefix
    return "", ""


class SentenceTransformerEmbedder:
    def __init__(self, model: Any, model_name: str, query_cache_size: int = 512) -> None:
        self._model = model
        self._name = model_name
        self._dimension = int(model.get_embedding_dimension())
        self._max_tokens = int(model.max_seq_length or 512)
        self._query_prefix, self._document_prefix = prefixes_for(model_name, model.prompts)
        # Tokenizers and the forward pass share mutable state, so one call runs at a time.
        self._lock = threading.Lock()
        self._cache: OrderedDict[str, Vectors] = OrderedDict()
        self._cache_size = query_cache_size

    @property
    def model_name(self) -> str:
        return self._name

    @property
    def dimension(self) -> int:
        return self._dimension

    @property
    def max_tokens(self) -> int:
        return self._max_tokens

    def embed_documents(self, texts: list[str], batch_size: int = 32) -> Vectors:
        if not texts:
            return np.empty((0, self._dimension), dtype=np.float32)
        return self._encode([self._document_prefix + text for text in texts], batch_size)

    def embed_query(self, text: str, *, use_cache: bool = True) -> Vectors:
        if use_cache:
            with self._lock:
                cached = self._cache.get(text)
                if cached is not None:
                    self._cache.move_to_end(text)
                    return cached
        vector: Vectors = self._encode([self._query_prefix + text], 1)[0]
        if use_cache:
            vector.setflags(write=False)
            with self._lock:
                self._cache[text] = vector
                if len(self._cache) > self._cache_size:
                    self._cache.popitem(last=False)
        return vector

    def count_tokens(self, texts: list[str]) -> list[int]:
        if not texts:
            return []
        with self._lock:
            encoded = self._model.tokenizer(
                texts,
                add_special_tokens=False,
                truncation=False,
                padding=False,
                return_attention_mask=False,
                verbose=False,
            )
        return [len(ids) for ids in encoded["input_ids"]]

    def _encode(self, texts: list[str], batch_size: int) -> Vectors:
        with self._lock:
            vectors = self._model.encode(
                texts,
                batch_size=batch_size,
                normalize_embeddings=True,
                convert_to_numpy=True,
                show_progress_bar=False,
            )
        return np.ascontiguousarray(vectors, dtype=np.float32)
