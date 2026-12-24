from itertools import pairwise

import pytest

from app.ingestion.chunking import Chunker, split_sentences
from app.ingestion.types import Block, BlockKind


def words(texts: list[str]) -> list[int]:
    return [len(text.split()) for text in texts]


def sentence(name: str, length: int = 5) -> str:
    return " ".join([name.capitalize(), *["word"] * (length - 2), "end."])


def paragraph(prefix: str, sentences: int) -> str:
    return " ".join(sentence(f"{prefix}{n}") for n in range(sentences))


def test_splits_sentences_but_not_abbreviations() -> None:
    text = "Use a cache, e.g. Redis. See Fig. 3 for details. Version 1.2 is out! Is it? Yes."
    assert split_sentences(text) == [
        "Use a cache, e.g. Redis.",
        "See Fig. 3 for details.",
        "Version 1.2 is out!",
        "Is it?",
        "Yes.",
    ]


def test_respects_the_size_and_loses_nothing() -> None:
    text = paragraph("s", 40)
    chunks = Chunker(30, 0, words).split([Block(text)])
    assert all(chunk.token_count <= 36 for chunk in chunks)  # a short tail may add a fifth
    assert " ".join(chunk.text for chunk in chunks) == text
    assert [chunk.index for chunk in chunks] == list(range(len(chunks)))


def test_overlap_repeats_whole_sentences() -> None:
    chunks = Chunker(30, 10, words).split([Block(paragraph("s", 20))])
    for before, after in pairwise(chunks):
        shared = after.text[: after.text.index("end.") + 4]
        assert shared in before.text


def test_chunks_never_cross_pages() -> None:
    blocks = [Block(sentence(f"p{page}"), page_number=page) for page in (1, 2, 3)]
    chunks = Chunker(100, 20, words).split(blocks)
    assert [(c.page_number, c.text) for c in chunks] == [
        (page, sentence(f"p{page}")) for page in (1, 2, 3)
    ]


def test_large_sections_stay_separate_and_keep_their_heading() -> None:
    blocks = [
        Block(paragraph("a", 5), heading_path=("Doc", "One")),
        Block(paragraph("b", 5), heading_path=("Doc", "Two")),
    ]
    chunks = Chunker(60, 0, words).split(blocks)
    assert [c.section for c in chunks] == ["Doc > One", "Doc > Two"]


def test_small_sibling_sections_are_combined_with_their_heading() -> None:
    blocks = [
        Block("Tiny.", heading_path=("Doc", "One")),
        Block("Also tiny.", heading_path=("Doc", "Two")),
        Block("Elsewhere.", heading_path=("Other", "Three")),
    ]
    chunks = Chunker(50, 0, words).split(blocks)
    assert [c.text for c in chunks] == ["Tiny.\n\nTwo\n\nAlso tiny.", "Elsewhere."]


def test_oversized_units_are_broken_up() -> None:
    chunks = Chunker(10, 0, words).split([Block(" ".join(f"w{n}" for n in range(95)))])
    assert all(c.token_count <= 12 for c in chunks)
    assert " ".join(c.text for c in chunks).split() == [f"w{n}" for n in range(95)]


def test_a_single_enormous_token_terminates() -> None:
    chunks = Chunker(10, 0, lambda texts: [len(t) for t in texts]).split([Block("x" * 95)])
    assert "".join(c.text for c in chunks) == "x" * 95


def test_code_keeps_its_lines() -> None:
    code = "def f():\n    return 1"
    chunks = Chunker(50, 0, words).split([Block(code, BlockKind.CODE)])
    assert chunks[0].text == code
    assert chunks[0].kinds == ["code"]


@pytest.mark.parametrize(("size", "overlap"), [(0, 0), (10, 6), (10, -1)])
def test_rejects_impossible_settings(size: int, overlap: int) -> None:
    with pytest.raises(ValueError):
        Chunker(size, overlap, words)


def test_empty_input() -> None:
    assert Chunker(10, 0, words).split([]) == []
