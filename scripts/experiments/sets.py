"""Public question sets for retrieval experiments, downloaded once into ``.cache/experiments``.

They are not part of the repository and not used by the application. Every set is split, so that a
value can be tuned on one half and reported on the other.

scifact   English, scientific claims and abstracts. BEIR, https://github.com/beir-cellar/beir
          tuned on "train", reported on "test". Claims CC BY 4.0, abstracts ODC-By 1.0
xquad-ar  Arabic, questions on Wikipedia paragraphs. https://github.com/google-deepmind/xquad
          translated by professionals from English. CC BY-SA 4.0
piaf-fr   French, questions on Wikipedia paragraphs. https://huggingface.co/datasets/AgentPublic/piaf
          written in French. MIT
"""

# ruff: noqa: S310
from __future__ import annotations

import io
import json
import time
import urllib.request
import zipfile
from dataclasses import dataclass
from pathlib import Path

CACHE = Path(__file__).resolve().parents[2] / ".cache" / "experiments"
_SCIFACT = "https://public.ukp.informatik.tu-darmstadt.de/thakur/BEIR/datasets/scifact.zip"
_XQUAD = "https://raw.githubusercontent.com/google-deepmind/xquad/master/xquad.ar.json"
_PIAF = (
    "https://datasets-server.huggingface.co/rows?dataset=AgentPublic%2Fpiaf&config=plain_text"
    "&split=train&length=100&offset="
)


@dataclass(slots=True, frozen=True)
class Question:
    id: str
    text: str
    relevant: frozenset[int]


@dataclass(slots=True, frozen=True)
class QuestionSet:
    name: str
    passages: list[str]
    tune: list[Question]
    report: list[Question]


def load(name: str) -> QuestionSet:
    return {"scifact": _scifact, "xquad-ar": _xquad, "xquad-ar-en": _across, "piaf-fr": _piaf}[
        name
    ]()


def _get(url: str) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": "retrieval-experiments"})
    for attempt in range(6):
        try:
            with urllib.request.urlopen(request, timeout=60) as response:
                return response.read()
        except OSError:  # the rows service limits how often it is asked
            if attempt == 5:
                raise
            time.sleep(4 * (attempt + 1))
    raise AssertionError


def _cached(name: str, url: str) -> bytes:
    path = CACHE / name
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(_get(url))
    return path.read_bytes()


def _scifact() -> QuestionSet:
    archive = zipfile.ZipFile(io.BytesIO(_cached("scifact.zip", _SCIFACT)))

    def rows(name: str) -> list[dict[str, str]]:
        return [json.loads(line) for line in archive.read(f"scifact/{name}").splitlines()]

    corpus = rows("corpus.jsonl")
    position = {row["_id"]: index for index, row in enumerate(corpus)}
    texts = {row["_id"]: row["text"] for row in rows("queries.jsonl")}

    def split(name: str) -> list[Question]:
        relevant: dict[str, set[int]] = {}
        for line in archive.read(f"scifact/qrels/{name}.tsv").decode().splitlines()[1:]:
            query, document, score = line.split("\t")
            if int(score) > 0:
                relevant.setdefault(query, set()).add(position[document])
        return [Question(q, texts[q], frozenset(found)) for q, found in relevant.items()]

    passages = [f"{row['title']}\n{row['text']}" for row in corpus]
    return QuestionSet("scifact", passages, split("train"), split("test"))


def _paragraphs(name: str, rows: list[tuple[str, str, str, str]]) -> QuestionSet:
    """Rows of (article, paragraph, question id, question). Articles are split, not questions, so
    nothing about a reported article is seen while tuning."""
    position: dict[str, int] = {}
    articles: dict[str, int] = {}
    halves: tuple[list[Question], list[Question]] = ([], [])
    for article, paragraph, identifier, text in rows:
        number = articles.setdefault(article, len(articles))
        index = position.setdefault(paragraph, len(position))
        halves[number % 2].append(Question(identifier, text, frozenset({index})))
    return QuestionSet(name, list(position), *halves)


def _xquad() -> QuestionSet:
    data = json.loads(_cached("xquad.ar.json", _XQUAD))["data"]
    return _paragraphs(
        "xquad-ar",
        [
            (article["title"], paragraph["context"], question["id"], question["question"])
            for article in data
            for paragraph in article["paragraphs"]
            for question in paragraph["qas"]
        ],
    )


def _across() -> QuestionSet:
    """The Arabic questions about the same paragraphs in English."""
    arabic = _xquad()
    english = json.loads(_cached("xquad.en.json", _XQUAD.replace(".ar.", ".en.")))["data"]
    passages = [p["context"] for article in english for p in article["paragraphs"]]
    assert len(passages) == len(arabic.passages)
    return QuestionSet("xquad-ar-en", passages, arabic.tune, arabic.report)


def _piaf() -> QuestionSet:
    path = CACHE / "piaf.json"
    if not path.exists():
        rows: list[dict[str, str]] = []
        while True:
            page = json.loads(_get(_PIAF + str(len(rows))))
            rows += [
                {key: entry["row"][key] for key in ("title", "context", "id", "question")}
                for entry in page["rows"]
            ]
            if len(rows) >= page["num_rows_total"]:
                break
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(rows, ensure_ascii=False), encoding="utf-8")
    loaded = json.loads(path.read_text(encoding="utf-8"))
    return _paragraphs(
        "piaf-fr", [(r["title"], r["context"], r["id"], r["question"]) for r in loaded]
    )
