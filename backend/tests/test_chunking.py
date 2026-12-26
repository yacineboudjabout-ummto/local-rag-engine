import hashlib
import json
from itertools import pairwise
from pathlib import Path

import pytest

from app.core.model_registry import ModelRegistry
from app.database.repositories import compose_index_text
from app.ingestion.chunking import Chunker, split_sentences
from app.ingestion.extractors import get_extractor
from app.ingestion.types import Block, BlockKind
from app.ingestion.validation import file_type_for
from app.retrieval.text import tokenize
from tests.conftest import EXAMPLES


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


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        (
            "Le service est arrêté. Établissez la connexion. À midi, tout reprend.",
            ["Le service est arrêté.", "Établissez la connexion.", "À midi, tout reprend."],
        ),
        (
            "Qui valide ? L'équipe. « C'est prêt. » Il part.",
            ["Qui valide ?", "L'équipe.", "« C'est prêt. »", "Il part."],
        ),
        (
            "توقفت الخدمة. هل تعمل الآن؟ نعم، تعمل.",
            ["توقفت الخدمة.", "هل تعمل الآن؟", "نعم، تعمل."],
        ),
        (
            "Сервер остановлен. Он запустится завтра.",
            ["Сервер остановлен.", "Он запустится завтра."],
        ),
        ("服务已停止。现在运行吗？是的。", ["服务已停止。", "现在运行吗？", "是的。"]),
        ("Voir l'art. 5 et le chap. 2. Mme. Durand signe, cf. annexe.", [
            "Voir l'art. 5 et le chap. 2.", "Mme. Durand signe, cf. annexe.",
        ]),
        ("It sold well... iPads did not.", ["It sold well... iPads did not."]),
    ],
)  # fmt: skip
def test_splits_sentences_in_other_languages(text: str, expected: list[str]) -> None:
    assert split_sentences(text) == expected


def test_example_documents_are_split_and_tokenized_as_in_1_0(models: ModelRegistry) -> None:
    """The published benchmark stays comparable only while English behaves the same."""

    def digest(value: object) -> str:
        return hashlib.sha256(json.dumps(value, ensure_ascii=False).encode()).hexdigest()[:16]

    frozen = Path(__file__).parent / "fixtures" / "example-chunks-1.0.json"
    embedder = models.embedder("BAAI/bge-small-en-v1.5")
    actual = {}
    for path in sorted((EXAMPLES / "documents").iterdir()):
        blocks = get_extractor(file_type_for(path.name)[0]).extract(path).blocks
        chunks = Chunker(220, 40, embedder.count_tokens).split(blocks)
        actual[path.name] = {
            "chunks": len(chunks),
            "text": digest([[c.text, c.page_number, c.section] for c in chunks]),
            "tokens": digest([tokenize(compose_index_text(c.section, c.text)) for c in chunks]),
        }
    expected = json.loads(frozen.read_text())
    # 2.0 reads the ruled table in this file row by row. The words and their order are the same,
    # so the tokens still have to match 1.0.
    expected["disaster-recovery.pdf"]["text"] = "18b9baf6b0dc3402"
    assert actual == expected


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
