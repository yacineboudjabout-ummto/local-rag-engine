"""Tokenizer, BM25 and rank fusion."""

import json
import random
from pathlib import Path

import numpy as np
import pytest
from rank_bm25 import BM25Okapi

from app.core.errors import InvalidInputError
from app.retrieval.bm25 import BM25Index, PostingsBM25
from app.retrieval.fusion import reciprocal_rank_fusion
from app.retrieval.text import preprocess_query, stem, tokenize

# --------------------------------------------------------------- tokenizer


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("The Error ERR-4012 occurred", ["error", "err-4012", "err", "4012", "occurred"]),
        ("max_connections", ["max_connections", "max", "connection"]),
        ("C++ and C#", ["c++", "c#"]),
        ("TLS 1.3", ["tls", "1.3"]),
        ("the customer's keys", ["customer", "key"]),
        ("Größe naïve", ["große", "naive"]),
        ("what is it", []),
        ("GW\u2011504", ["gw-504", "gw", "504"]),  # non-breaking hyphen, common in PDFs
        ("L'équipe d'astreinte", ["equipe", "astreinte"]),
        ("don't", ["don't"]),
        ("المُحَرِّك", ["محرك"]),  # vowel marks are optional in Arabic
        ("إدارة الأنظمة", ["ادار", "انظم"]),  # so are several letter forms
        ("على مـــدى", ["مد"]),
        ("", []),
    ],
)
def test_tokenize(text: str, expected: list[str]) -> None:
    assert tokenize(text) == expected


def test_stemming_only_folds_plurals() -> None:
    pairs = {"policies": "policy", "boxes": "box", "caches": "cach", "services": "service"}
    assert {word: stem(word) for word in pairs} == pairs
    assert [stem(w) for w in ("status", "class", "analysis", "gas")] == [
        "status", "class", "analysis", "gas",
    ]  # fmt: skip


def test_singular_and_plural_meet() -> None:
    for one, many in [("cache", "caches"), ("query", "queries"), ("index", "indexes")]:
        assert tokenize(one) == tokenize(many)


def test_preprocess_query() -> None:
    query = preprocess_query("  What\u00a0about   GW-504? GW-504! ")
    assert query.text == "What about GW-504? GW-504!"
    assert query.tokens == ["gw-504", "gw", "504"]


@pytest.mark.parametrize("query", ["", "   ", "\u200b\n"])
def test_empty_query_is_rejected(query: str) -> None:
    with pytest.raises(InvalidInputError):
        preprocess_query(query)


# -------------------------------------------------------------------- BM25


def test_scores_equal_rank_bm25() -> None:
    generator = random.Random(1)
    vocabulary = [f"t{n}" for n in range(60)]
    corpus = [
        generator.choices(vocabulary, k=generator.randint(1, 40)) + (["common"] * (n % 3 > 0))
        for n in range(200)
    ]
    reference, ours = BM25Okapi(corpus), PostingsBM25(corpus)
    for _ in range(50):
        query = [*generator.choices(vocabulary, k=4), "common", "unknown"]
        np.testing.assert_allclose(ours.get_scores(query), reference.get_scores(query), rtol=1e-12)


@pytest.fixture
def index() -> BM25Index:
    index = BM25Index()
    index.add(
        {
            10: "The gateway returns GW-504 when an upstream service times out.",
            20: "The gateway returns GW-429 when a client is rate limited.",
            30: "Compaction merges sorted files in the background.",
            40: "Vacation days can be carried over.",
        }
    )
    return index


def test_exact_identifiers_win(index: BM25Index) -> None:
    assert index.search(tokenize("GW-429"), 4)[0][0] == 20
    assert index.search(tokenize("504"), 4)[0][0] == 10


def test_only_matching_chunks_are_returned(index: BM25Index) -> None:
    assert [i for i, _ in index.search(tokenize("compaction"), 10)] == [30]
    assert index.search(tokenize("nonexistent"), 10) == []
    assert index.search([], 10) == []


def test_changes_are_visible(index: BM25Index) -> None:
    index.remove([30])
    assert index.search(["compaction"], 5) == []
    index.add({50: "compaction again"})
    assert index.search(["compaction"], 5)[0][0] == 50


def test_empty_index() -> None:
    assert BM25Index().search(["anything"], 5) == []


def test_bm25_persistence(index: BM25Index, tmp_path: Path) -> None:
    stored = BM25Index(tmp_path)
    stored.add({1: "alpha beta", 2: "beta gamma"})
    stored.save()
    restored = BM25Index(tmp_path)
    assert restored.load()
    assert restored.search(["beta"], 5) == stored.search(["beta"], 5)


def test_unusable_bm25_files_are_ignored(tmp_path: Path) -> None:
    index = BM25Index(tmp_path)
    assert not index.load()
    (tmp_path / "bm25.json").write_text("{broken")
    assert not index.load()
    (tmp_path / "bm25.json").write_text(json.dumps({"tokenizer": -1, "chunks": []}))
    assert not index.load()


# ------------------------------------------------------------------ fusion


def test_rrf_matches_the_formula() -> None:
    fused = dict(reciprocal_rank_fusion([["a", "b", "c"], ["c", "a"]], k=60))
    assert fused["a"] == pytest.approx(1 / 61 + 1 / 62)
    assert fused["b"] == pytest.approx(1 / 62)
    assert fused["c"] == pytest.approx(1 / 63 + 1 / 61)


def test_rrf_prefers_agreement_over_a_single_first_place() -> None:
    fused = reciprocal_rank_fusion([["x", "both"], ["y", "both"]], k=60)
    assert fused[0][0] == "both"


def test_rrf_weights() -> None:
    lists = [["a", "b"], ["b", "a"]]
    assert reciprocal_rank_fusion(lists, weights=[2, 1])[0][0] == "a"
    assert reciprocal_rank_fusion(lists, weights=[1, 2])[0][0] == "b"
    assert reciprocal_rank_fusion([["a"], ["b"]], weights=[1, 0]) == [("a", 1 / 61)]


def test_rrf_ignores_repeated_items() -> None:
    assert dict(reciprocal_rank_fusion([["a", "a"]], k=1)) == {"a": 0.5}


def test_rrf_edge_cases() -> None:
    assert reciprocal_rank_fusion([]) == []
    assert reciprocal_rank_fusion([[], []]) == []
    for kwargs in ({"k": 0}, {"weights": [1]}, {"weights": [1, -1]}):
        with pytest.raises(ValueError):
            reciprocal_rank_fusion([["a"], ["b"]], **kwargs)


@pytest.mark.parametrize(
    ("question", "passage"),
    [
        ("l'hébergé", "HEBERGES"),  # accents are often left out
        ("les chevaux", "un cheval"),
        ("les réseaux", "le réseau"),
        ("كيف تعمل الشبكة", "شبكات الشركة"),  # article, plural
        ("وبالمدينة والسيارة", "بالمدينه سيارة"),
    ],
)
def test_forms_of_a_word_meet_in_french_and_arabic(question: str, passage: str) -> None:
    assert set(tokenize(question)) & set(tokenize(passage))


def test_function_words_of_french_and_arabic_are_no_keywords() -> None:
    assert tokenize("Quelle est l'adresse de votre réseau ?") == ["adress", "reseau"]
    assert tokenize("ما هي هذه التي في") == []


def test_a_french_word_in_capitals_is_a_name() -> None:
    assert tokenize("DES encryption") == ["des", "encryption"]
    assert tokenize("la taille des clés") == ["taille", "cle"]
