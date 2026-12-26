"""Vector store, index consistency and the four strategies, on the real models."""

from pathlib import Path

import numpy as np
import pytest

from app.core.model_registry import ModelRegistry
from app.database.engine import Database
from app.database.repositories import ChunkRepository, DocumentRepository, NewChunk
from app.embeddings.sentence_transformer import prefixes_for
from app.models.retrieval import RetrievalParams, SearchResponse, Strategy
from app.retrieval.engine import RetrievalEngine
from app.retrieval.faiss_store import FaissVectorStore
from app.retrieval.index import CorpusIndex, EmbeddedDocument

MODEL = "BAAI/bge-small-en-v1.5"
RERANKER = "cross-encoder/ms-marco-MiniLM-L6-v2"

PASSAGES = [
    "The gateway returns GW-504 when an upstream service does not answer within 30 seconds.",
    "The gateway returns GW-429 when a client sends more requests than its plan allows.",
    "Employees receive 28 days of paid vacation every year in addition to public holidays.",
    "Deleting a key writes a tombstone; compaction frees the disk space after 72 hours.",
    "Laptops lock automatically after five minutes without activity.",
    "Invoices are issued on the second day of each month and are payable within 14 days.",
]

# ------------------------------------------------------------------- FAISS


def unit_vectors(count: int, dimension: int = 8) -> np.ndarray:
    vectors = np.random.default_rng(0).normal(size=(count, dimension)).astype(np.float32)
    return vectors / np.linalg.norm(vectors, axis=1, keepdims=True)


def test_faiss_search_matches_brute_force() -> None:
    vectors = unit_vectors(50)
    store = FaissVectorStore(None)
    store.reset(8, {})
    store.add(range(100, 150), vectors)
    found = store.search(vectors[7], 5)
    similarity = vectors @ vectors[7]
    expected = np.argsort(-similarity)[:5]
    assert [i for i, _ in found] == [100 + int(e) for e in expected]
    assert [s for _, s in found] == pytest.approx([float(similarity[e]) for e in expected])


def test_faiss_remove_and_limits() -> None:
    store = FaissVectorStore(None)
    assert store.search(unit_vectors(1)[0], 3) == []
    store.reset(8, {})
    store.add([1, 2, 3], unit_vectors(3))
    assert store.remove([2, 99]) == 1
    assert store.ids() == {1, 3}
    assert len(store.search(unit_vectors(1)[0], 10)) == 2
    with pytest.raises(ValueError):
        store.add([4], unit_vectors(1, 4))


def test_faiss_persistence(tmp_path: Path) -> None:
    store = FaissVectorStore(tmp_path)
    store.reset(8, {"embedding_model": "m"})
    store.add([5, 6], unit_vectors(2))
    store.save()
    restored = FaissVectorStore(tmp_path)
    assert restored.load()
    assert restored.ids() == {5, 6}
    assert restored.metadata == {"embedding_model": "m"}
    assert restored.search(unit_vectors(2)[1], 1)[0][0] == 6
    (tmp_path / "vectors.faiss").write_bytes(b"garbage")
    assert not FaissVectorStore(tmp_path).load()


# -------------------------------------------------------------- embeddings


def test_embeddings_are_normalized_and_meaningful(models: ModelRegistry) -> None:
    embedder = models.embedder(MODEL)
    vectors = embedder.embed_documents(PASSAGES, batch_size=2)
    assert vectors.shape == (6, embedder.dimension)
    assert np.linalg.norm(vectors, axis=1) == pytest.approx(np.ones(6), abs=1e-5)
    assert int(np.argmax(vectors @ embedder.embed_query("How much time off do I get?"))) == 2
    assert embedder.embed_documents([]).shape == (0, embedder.dimension)


def test_batch_size_does_not_change_embeddings(models: ModelRegistry) -> None:
    embedder = models.embedder(MODEL)
    one, many = (embedder.embed_documents(PASSAGES, batch_size=size) for size in (1, 6))
    np.testing.assert_allclose(one, many, atol=1e-5)


def test_query_cache(models: ModelRegistry) -> None:
    embedder = models.embedder(MODEL)
    first = embedder.embed_query("cached?")
    assert embedder.embed_query("cached?") is first
    assert embedder.embed_query("cached?", use_cache=False) is not first


def test_models_are_loaded_once(models: ModelRegistry) -> None:
    assert models.embedder(MODEL) is models.embedder(MODEL)
    assert models.reranker(RERANKER) is models.reranker(RERANKER)


def test_query_prefixes() -> None:
    assert prefixes_for("BAAI/bge-small-en-v1.5")[0].startswith("Represent this sentence")
    assert prefixes_for("intfloat/e5-small-v2") == ("query: ", "passage: ")
    assert prefixes_for("sentence-transformers/all-MiniLM-L6-v2") == ("", "")
    assert prefixes_for("any", {"query": "q: ", "document": ""}) == ("q: ", "")


# ------------------------------------------------------------------- index


class Corpus:
    def __init__(self, directory: Path, models: ModelRegistry) -> None:
        self.models = models
        self.directory = directory
        self.database = Database(directory / "test.db")
        self.database.prepare()
        self.documents = DocumentRepository(self.database)
        self.chunks = ChunkRepository(self.database)
        self.index = self.open()

    def open(self) -> CorpusIndex:
        index = CorpusIndex(self.chunks, self.models, self.directory / "indexes")
        index.open()
        index.repair()
        return index

    def add(self, document_id: str, texts: list[str]) -> None:
        if self.documents.get(document_id) is None:
            self.documents.create(
                id=document_id, filename=f"{document_id}.md", content_hash=document_id,
                file_type="markdown", stored_path="x", size_bytes=1, status="ready", meta={},
            )  # fmt: skip
        chunks = [NewChunk(f"{document_id}_{n}", n, n + 1, None, t, 1) for n, t in enumerate(texts)]
        vectors = self.models.embedder(MODEL).embed_documents(texts)
        self.index.replace_document(EmbeddedDocument(document_id, chunks, vectors), MODEL)

    def search(self, query: str, strategy: Strategy, **params: float) -> SearchResponse:
        engine = RetrievalEngine(self.index, self.models)
        return engine.search(
            query, strategy, RetrievalParams(**params), reranker_model=RERANKER, use_cache=False
        )


@pytest.fixture
def corpus(tmp_path: Path, models: ModelRegistry) -> Corpus:
    corpus = Corpus(tmp_path, models)
    corpus.add("doc", PASSAGES)
    return corpus


def test_replacing_a_document_leaves_no_leftovers(corpus: Corpus) -> None:
    corpus.add("doc", ["Completely new content about sailing boats."])
    assert len(corpus.index) == 1
    assert corpus.search("GW-504", Strategy.BM25).hits == []
    assert corpus.search("ships", Strategy.DENSE).hits[0].chunk_id == "doc_0"


def test_index_survives_a_restart(corpus: Corpus) -> None:
    before = corpus.search("rate limit", Strategy.HYBRID).hits
    corpus.index = corpus.open()
    assert corpus.search("rate limit", Strategy.HYBRID).hits == before
    assert corpus.index.embedding_model == MODEL


def test_index_repairs_itself(corpus: Corpus) -> None:
    """Simulates a crash between the database commit and saving the index files."""
    expected = corpus.search("vacation", Strategy.HYBRID).hits
    for name in ("vectors.faiss", "vectors.json", "bm25.json"):
        (corpus.directory / "indexes" / name).unlink()
    corpus.index = corpus.open()
    repaired = corpus.search("vacation", Strategy.HYBRID).hits
    assert [h.chunk_id for h in repaired] == [h.chunk_id for h in expected]

    corpus.documents.delete("doc")  # rows gone, vectors still on disk
    corpus.index = corpus.open()
    assert len(corpus.index) == 0


def test_a_repair_shows_its_progress_and_what_is_ready_can_be_searched(corpus: Corpus) -> None:
    """The server has to answer while a large library is embedded again."""
    corpus.add("other", ["A paragraph about sailing boats."])
    lost = corpus.chunks.row_ids("doc")
    corpus.index._vectors.remove(lost)
    corpus.index._vectors.save()

    index = CorpusIndex(corpus.chunks, corpus.models, corpus.directory / "indexes")
    index.open()
    assert index.pending == (0, len(PASSAGES))
    corpus.index = index
    assert corpus.search("ships", Strategy.DENSE).hits[0].chunk_id == "other_0"

    seen = []
    index.repair(batch=2, on_progress=lambda: seen.append(index.pending))
    assert seen == [(2, 6), (4, 6), None]
    assert index.pending is None
    assert corpus.search("vacation", Strategy.DENSE).hits[0].chunk_id == "doc_2"


def test_a_document_deleted_during_a_repair_does_not_come_back(corpus: Corpus) -> None:
    (corpus.directory / "indexes" / "vectors.faiss").unlink()
    index = CorpusIndex(corpus.chunks, corpus.models, corpus.directory / "indexes")
    index.open()

    def delete() -> None:
        row_ids = corpus.chunks.row_ids("doc")
        corpus.documents.delete("doc")
        index.forget(row_ids)

    index.repair(batch=2, on_progress=delete)
    assert len(index) == 0


def test_vectors_of_different_models_cannot_be_mixed(corpus: Corpus) -> None:
    class Other:
        dimension = 384

    corpus.models._embedders["other"] = Other()  # type: ignore[assignment]
    document = EmbeddedDocument("doc", [], np.empty((0, 384), dtype=np.float32))
    try:
        with pytest.raises(RuntimeError, match="cannot add"):
            corpus.index.replace_document(document, "other")
    finally:
        del corpus.models._embedders["other"]


# -------------------------------------------------------------- strategies


def test_dense_finds_paraphrases(corpus: Corpus) -> None:
    response = corpus.search("How much time off do I get?", Strategy.DENSE)
    top = response.hits[0]
    assert top.chunk_id == "doc_2"
    assert (top.filename, top.page_number, top.text) == ("doc.md", 3, PASSAGES[2])
    assert top.score == top.scores.dense_score
    assert top.scores.bm25_score is None
    assert set(response.timings_ms) == {"preprocess", "embed_query", "vector_search", "load_chunks"}


def test_bm25_finds_exact_codes(corpus: Corpus) -> None:
    response = corpus.search("GW-429", Strategy.BM25)
    assert response.hits[0].chunk_id == "doc_1"
    assert response.hits[0].scores.dense_score is None
    assert "embed_query" not in response.timings_ms  # no model inference for keyword search


def test_hybrid_scores_are_rrf_scores(corpus: Corpus) -> None:
    response = corpus.search("GW-504 upstream", Strategy.HYBRID, rrf_k=10, final_top_k=6)
    for hit in response.hits:
        parts = [r for r in (hit.scores.dense_rank, hit.scores.bm25_rank) if r is not None]
        assert hit.score == pytest.approx(sum(1 / (10 + rank) for rank in parts))
    assert [h.score for h in response.hits] == sorted(
        (h.score for h in response.hits), reverse=True
    )


def test_zero_weight_skips_a_retriever(corpus: Corpus) -> None:
    response = corpus.search("GW-504", Strategy.HYBRID, dense_weight=0)
    assert "embed_query" not in response.timings_ms
    response = corpus.search("GW-504", Strategy.HYBRID, bm25_weight=0)
    assert "bm25" not in response.timings_ms


def test_reranker_decides_the_final_order(corpus: Corpus) -> None:
    query = "When is disk space freed after deleting?"
    response = corpus.search(query, Strategy.HYBRID_RERANK, final_top_k=3)
    assert response.hits[0].chunk_id == "doc_3"
    scores = [hit.scores.rerank_score for hit in response.hits]
    assert None not in scores
    assert scores == sorted(scores, reverse=True)
    assert [h.score for h in response.hits] == scores
    direct = corpus.models.reranker(RERANKER).score(query, [h.text for h in response.hits])
    assert direct == pytest.approx(scores, abs=1e-3)


def test_only_the_requested_candidates_are_reranked(corpus: Corpus) -> None:
    response = corpus.search("gateway", Strategy.HYBRID_RERANK, rerank_candidates=2, final_top_k=5)
    reranked = [hit.scores.rerank_score is not None for hit in response.hits]
    assert reranked == [True, True, False, False, False]


@pytest.mark.parametrize("strategy", list(Strategy))
def test_final_top_k_and_empty_index(
    corpus: Corpus, strategy: Strategy, tmp_path: Path, models: ModelRegistry
) -> None:
    assert len(corpus.search("the gateway returns", strategy, final_top_k=2).hits) == 2
    empty = Corpus(tmp_path / "empty", models).search("anything", strategy)
    assert empty.hits == [] and empty.index_size == 0


def test_query_without_keywords_still_works(corpus: Corpus) -> None:
    assert corpus.search("what is it", Strategy.BM25).hits == []
    assert corpus.search("what is it", Strategy.HYBRID_RERANK).hits


def test_reranking_nothing(models: ModelRegistry) -> None:
    assert models.reranker(RERANKER).score("query", []) == []
