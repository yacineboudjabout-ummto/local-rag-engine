"""Datasets made from the user's own library.

A question is saved with the quote that answers it, in the same file format as every other
dataset. The document is copied beside the file, so the dataset stays complete when the library
changes, and works from the command line as well.
"""

from __future__ import annotations

import json
import re
import shutil
import threading
import uuid
from pathlib import Path

from app.core.config import AppConfig
from app.core.errors import ConflictError, InvalidInputError, NotFoundError
from app.evaluation.dataset import Dataset, DatasetCatalog, Evidence, Question, normalize
from app.ingestion.extractors import get_extractor
from app.ingestion.service import IngestionService
from app.models.runs import DatasetDetail, EvidenceIn, QuestionIn

_KEY = re.compile(r"[a-z0-9][a-z0-9_-]{0,39}")


class DatasetAuthor:
    def __init__(
        self, config: AppConfig, catalog: DatasetCatalog, ingestion: IngestionService
    ) -> None:
        self._config = config
        self._catalog = catalog
        self._ingestion = ingestion
        self._lock = threading.Lock()

    def detail(self, key: str) -> DatasetDetail:
        return self._detail(key, self._catalog.load(key).dataset)

    def add(self, key: str, change: QuestionIn) -> DatasetDetail:
        if not _KEY.fullmatch(key):
            raise InvalidInputError(
                "Use a short name of small letters, digits, hyphens and underscores."
            )
        with self._lock:
            known = key in self._catalog.available()
            if known and not self._catalog.is_own(key):
                raise ConflictError("The example questions cannot be changed. Choose a new name.")
            dataset = self._catalog.load(key).dataset if known else None
            evidence = [self._evidence(item) for item in change.evidence]
            question = Question(
                id=uuid.uuid4().hex[:8],
                question=" ".join(change.question.split()),
                category=change.category,
                evidence=evidence,
                expected_answer=change.expected_answer,
            )
            questions = [*(dataset.questions if dataset else []), question]
            documents = [
                *(dataset.documents if dataset else []),
                *(item.document for item in evidence),
            ]
            updated = Dataset(
                name=dataset.name if dataset else key.replace("-", " ").replace("_", " "),
                version=dataset.version if dataset else "1",
                description=dataset.description if dataset else "Made from the library",
                documents=list(dict.fromkeys(documents)),
                questions=questions,
            )
            self._write(key, updated)
            return self._detail(key, updated)

    def remove(self, key: str, question_id: str) -> DatasetDetail:
        with self._lock:
            if key in self._catalog.available() and not self._catalog.is_own(key):
                raise ConflictError("The example questions cannot be changed.")
            dataset = self._catalog.load(key).dataset
            questions = [q for q in dataset.questions if q.id != question_id]
            if len(questions) == len(dataset.questions):
                raise NotFoundError("This question does not exist any more.")
            if not questions:  # a dataset without questions is not one
                self._path(key).unlink()
                return DatasetDetail(
                    key=key, name=dataset.name, editable=True, documents=[], questions=[]
                )
            used = {item.document for q in questions for item in q.evidence}
            updated = dataset.model_copy(
                update={
                    "questions": questions,
                    "documents": [name for name in dataset.documents if name in used],
                }
            )
            self._write(key, updated)
            return self._detail(key, updated)

    def _evidence(self, item: EvidenceIn) -> Evidence:
        """Check the quote now. A label that cannot be found would only fail when a run starts."""
        row, path = self._ingestion.original(item.document_id)
        extracted = get_extractor(row.file_type, self._config.max_pdf_pages).extract(path)
        text = " ".join(
            block.text for block in extracted.blocks if item.page in (None, block.page_number)
        )
        if normalize(item.quote) not in normalize(text):
            raise InvalidInputError(f"This quote is not in {row.filename}. Mark it in the text.")
        copy = self._config.evaluation_dir / row.filename
        if not copy.exists():
            shutil.copyfile(path, copy)
        elif copy.read_bytes() != path.read_bytes():
            raise ConflictError(
                f"The test questions already use another document named '{row.filename}'."
            )
        return Evidence(document=row.filename, quote=item.quote, page=item.page)

    def _path(self, key: str) -> Path:
        return self._config.evaluation_dir / f"{key}.json"

    def _write(self, key: str, dataset: Dataset) -> None:
        path = self._path(key)
        temporary = path.with_name(path.name + ".tmp")
        content = dataset.model_dump(mode="json", exclude_none=True)
        temporary.write_text(json.dumps(content, ensure_ascii=False, indent=2) + "\n", "utf-8")
        temporary.replace(path)

    def _detail(self, key: str, dataset: Dataset) -> DatasetDetail:
        return DatasetDetail(
            key=key,
            name=dataset.name,
            editable=self._catalog.is_own(key),
            documents=dataset.documents,
            questions=dataset.questions,
        )
