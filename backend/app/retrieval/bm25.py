"""BM25 keyword index.

Scoring is ``rank_bm25.BM25Okapi``. That class scores every document in a Python loop for each
query term, so ``PostingsBM25`` keeps its statistics but looks terms up in an inverted index.
The scores are identical (see ``tests/test_lexical.py``); only documents that contain a query term
are touched.
"""

from __future__ import annotations

import json
import logging
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

import numpy as np
from numpy.typing import NDArray
from rank_bm25 import BM25Okapi

from app.retrieval.text import TOKENIZER_VERSION, tokenize

logger = logging.getLogger(__name__)


class PostingsBM25(BM25Okapi):
    def __init__(self, corpus: list[list[str]], k1: float = 1.5, b: float = 0.75) -> None:
        self.doc_freqs: list[dict[str, int]]
        super().__init__(corpus, k1=k1, b=b)
        length_norm = self.k1 * (1 - self.b + self.b * np.asarray(self.doc_len) / self.avgdl)
        postings: dict[str, tuple[list[int], list[int]]] = {}
        for position, frequencies in enumerate(self.doc_freqs):
            for term, count in frequencies.items():
                documents, counts = postings.setdefault(term, ([], []))
                documents.append(position)
                counts.append(count)
        # Everything except the query is known now, so each term's contribution is precomputed.
        self._postings: dict[str, tuple[NDArray[np.int64], NDArray[np.float64]]] = {}
        for term, (documents, counts) in postings.items():
            rows = np.asarray(documents, dtype=np.int64)
            tf = np.asarray(counts, dtype=np.float64)
            weight = self.idf[term] * tf * (self.k1 + 1) / (tf + length_norm[rows])
            self._postings[term] = (rows, weight)
        self.doc_freqs = []  # replaced by the postings; frees most of the memory

    def get_scores(self, query: Sequence[str]) -> NDArray[np.float64]:
        scores = np.zeros(self.corpus_size)
        for term in query:
            if (posting := self._postings.get(term)) is not None:
                rows, weight = posting
                scores[rows] += weight
        return scores

    def matching(self, query: Sequence[str]) -> NDArray[np.int64]:
        """Documents containing at least one query term."""
        rows = [self._postings[term][0] for term in query if term in self._postings]
        return np.unique(np.concatenate(rows)) if rows else np.empty(0, dtype=np.int64)


class BM25Index:
    """Maps chunk ids to BM25 scores. Statistics are corpus-wide, so any change needs a rebuild;
    the rebuild is deferred to the next search so that bulk uploads pay for it once."""

    def __init__(self, directory: Path | None = None) -> None:
        self._path = None if directory is None else directory / "bm25.json"
        self._tokens: dict[int, list[str]] = {}
        self._ids: NDArray[np.int64] = np.empty(0, dtype=np.int64)
        self._model: PostingsBM25 | None = None
        self._dirty = False

    def __len__(self) -> int:
        return len(self._tokens)

    def ids(self) -> set[int]:
        return set(self._tokens)

    def reset(self) -> None:
        self._tokens.clear()
        self._dirty = True

    def add(self, texts: Mapping[int, str]) -> None:
        for identifier, text in texts.items():
            self._tokens[identifier] = tokenize(text)
        self._dirty = True

    def remove(self, ids: Sequence[int]) -> None:
        for identifier in ids:
            self._tokens.pop(identifier, None)
        self._dirty = True

    def build(self) -> None:
        if not self._dirty:
            return
        items = [(identifier, tokens) for identifier, tokens in self._tokens.items() if tokens]
        self._ids = np.asarray([identifier for identifier, _ in items], dtype=np.int64)
        self._model = PostingsBM25([tokens for _, tokens in items]) if items else None
        self._dirty = False

    def search(
        self, query_tokens: Sequence[str], k: int, allowed: Sequence[int] | None = None
    ) -> list[tuple[int, float]]:
        """Best ``k`` chunks sharing at least one term with the query, among ``allowed`` if given.
        How rare a term is always refers to the whole library."""
        self.build()
        if self._model is None or not query_tokens or k <= 0:
            return []
        rows = self._model.matching(query_tokens)
        if allowed is not None:
            rows = rows[np.isin(self._ids[rows], np.asarray(allowed, dtype=np.int64))]
        if rows.size == 0:
            return []
        scores = self._model.get_scores(query_tokens)[rows]
        ids = self._ids[rows]
        order = np.lexsort((ids, -scores))[:k]  # ties resolve by id, so results are stable
        return [(int(ids[i]), float(scores[i])) for i in order]

    def save(self) -> None:
        """Tokens are stored as JSON rather than a pickle, which could execute code on load."""
        if self._path is None:
            return
        self._path.parent.mkdir(parents=True, exist_ok=True)
        payload: dict[str, Any] = {
            "tokenizer": TOKENIZER_VERSION,
            "chunks": [[identifier, tokens] for identifier, tokens in self._tokens.items()],
        }
        temporary = self._path.with_name(self._path.name + ".tmp")
        temporary.write_text(
            json.dumps(payload, ensure_ascii=False, separators=(",", ":")), encoding="utf-8"
        )
        temporary.replace(self._path)

    def load(self) -> bool:
        if self._path is None or not self._path.exists():
            return False
        try:
            payload = json.loads(self._path.read_text(encoding="utf-8"))
            if payload["tokenizer"] != TOKENIZER_VERSION:
                return False
            self._tokens = {int(identifier): tokens for identifier, tokens in payload["chunks"]}
        except (OSError, ValueError, KeyError, TypeError) as error:
            logger.warning("The stored BM25 index is unreadable and will be rebuilt: %s", error)
            return False
        self._dirty = True
        return True
