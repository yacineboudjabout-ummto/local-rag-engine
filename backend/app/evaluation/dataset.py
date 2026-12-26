"""Evaluation datasets.

Ground truth is stored as evidence quotes, not chunk ids. Chunk ids change whenever the chunk
size changes, which would silently invalidate the labels; a quote can be located again in any
chunking. ``resolve_evidence`` turns quotes into the relevant chunk ids of the current index.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Sequence
from dataclasses import dataclass
from difflib import SequenceMatcher
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from app.core.errors import InvalidInputError, NotFoundError
from app.database.repositories import StoredChunk

Category = Literal["semantic", "keyword", "mixed", "multi"]

# When a chunk boundary cuts a quote, a chunk holding at least this share of it is relevant.
_PARTIAL_MATCH = 0.5


class Evidence(BaseModel):
    model_config = ConfigDict(extra="forbid")

    document: str
    quote: str = Field(min_length=15)
    page: int | None = Field(None, ge=1)


class Question(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    question: str = Field(min_length=3)
    category: Category
    evidence: list[Evidence] = Field(min_length=1)
    expected_answer: str | None = None


class Dataset(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str
    version: str
    description: str
    documents: list[str] = Field(min_length=1)
    questions: list[Question] = Field(min_length=1)

    @model_validator(mode="after")
    def _consistent(self) -> Dataset:
        if len({q.id for q in self.questions}) != len(self.questions):
            raise ValueError("question ids must be unique")
        if len(set(self.documents)) != len(self.documents):
            raise ValueError("documents must be unique")
        known = set(self.documents)
        for question in self.questions:
            for item in question.evidence:
                if item.document not in known:
                    raise ValueError(f"{question.id} cites unknown document {item.document}")
        return self


@dataclass(slots=True, frozen=True)
class LoadedDataset:
    key: str
    dataset: Dataset
    document_paths: list[Path]
    fingerprint: str  # changes when the questions or any document change


class DatasetCatalog:
    """Finds datasets in ``examples/evaluation_dataset`` and ``data/evaluation``.

    Documents are looked up next to the dataset file and in ``examples/documents``.
    """

    def __init__(self, dataset_dirs: Sequence[Path], document_dirs: Sequence[Path]) -> None:
        self._dataset_dirs = list(dataset_dirs)
        self._document_dirs = list(document_dirs)

    def available(self) -> dict[str, Path]:
        return {
            path.stem: path
            for directory in reversed(self._dataset_dirs)
            for path in sorted(directory.glob("*.json"))
        }

    def is_own(self, key: str) -> bool:
        """Whether the dataset is the user's, i.e. in the last of the directories."""
        path = self.available().get(key)
        return path is not None and path.parent == self._dataset_dirs[-1]

    def load(self, key: str) -> LoadedDataset:
        path = self.available().get(key)  # a lookup, so the key can never become a path
        if path is None:
            raise NotFoundError(f"There is no evaluation dataset named '{key}'.")
        raw = path.read_bytes()
        try:
            dataset = Dataset.model_validate(json.loads(raw))
        except (ValidationError, ValueError) as error:
            raise InvalidInputError(
                f"The dataset '{key}' is invalid.", details=str(error)[:2000]
            ) from error
        digest = hashlib.sha256(raw)
        paths = []
        for name in dataset.documents:
            document = self._find(path.parent, name)
            digest.update(document.read_bytes())
            paths.append(document)
        return LoadedDataset(key, dataset, paths, digest.hexdigest()[:16])

    def _find(self, dataset_dir: Path, name: str) -> Path:
        if Path(name).name != name:
            raise InvalidInputError("Dataset documents must be plain file names.")
        for directory in (dataset_dir, *self._document_dirs):
            if (candidate := directory / name).is_file():
                return candidate
        raise InvalidInputError(f"The dataset document '{name}' was not found.")


def normalize(text: str) -> str:
    """Compare words only: extraction may change line breaks, bullets and quote styles."""
    return " ".join(re.findall(r"[^\W_]+", text.lower()))


def resolve_evidence(question: Question, chunks: Sequence[StoredChunk]) -> list[set[str]]:
    """For each evidence quote, the ids of the chunks that contain it."""
    resolved: list[set[str]] = []
    for item in question.evidence:
        quote = normalize(item.quote)
        candidates = [
            (chunk.id, normalize(chunk.text))
            for chunk in chunks
            if chunk.filename == item.document
            and (item.page is None or chunk.page_number == item.page)
        ]
        matches = {chunk_id for chunk_id, text in candidates if quote in text}
        if not matches:
            matches = {
                chunk_id
                for chunk_id, text in candidates
                if _longest_common(quote, text) >= _PARTIAL_MATCH * len(quote)
            }
        if not matches:
            raise InvalidInputError(
                f"The evidence of question '{question.id}' was not found in {item.document}.",
                details=item.quote,
            )
        resolved.append(matches)
    return resolved


def _longest_common(quote: str, text: str) -> int:
    matcher = SequenceMatcher(None, quote, text, autojunk=False)
    return matcher.find_longest_match().size
