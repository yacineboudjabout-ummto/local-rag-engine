"""Cross-encoder reranking."""

from __future__ import annotations

import threading
from typing import Any

import torch


class CrossEncoderReranker:
    """Reads query and passage together, which is slower but more precise than comparing
    two independent vectors. Scores are raw logits: comparable within one query only."""

    def __init__(self, model: Any, model_name: str) -> None:
        self._model = model
        self._name = model_name
        self._lock = threading.Lock()

    @property
    def model_name(self) -> str:
        return self._name

    def score(self, query: str, passages: list[str], batch_size: int = 8) -> list[float]:
        if not passages:
            return []
        with self._lock:
            scores = self._model.predict(
                [(query, passage) for passage in passages],
                batch_size=batch_size,
                activation_fn=torch.nn.Identity(),
                show_progress_bar=False,
                convert_to_numpy=True,
            )
        return [float(score) for score in scores.reshape(len(passages), -1)[:, 0]]
