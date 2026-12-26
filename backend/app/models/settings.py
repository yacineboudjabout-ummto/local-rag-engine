"""Settings that can be changed while the application runs."""

from __future__ import annotations

from typing import Annotated, Literal
from urllib.parse import urlsplit

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    SecretStr,
    field_validator,
    model_validator,
)

from app.models.retrieval import RetrievalParams, Strategy

LLMProviderName = Literal["none", "ollama", "openai"]
StaleReason = Literal["embedding_model", "chunking", "pipeline"]


def _clean_url(value: str) -> str:
    value = value.strip().rstrip("/")
    parts = urlsplit(value)
    if parts.scheme not in {"http", "https"} or not parts.hostname:
        raise ValueError("base_url must be an http:// or https:// address")
    if parts.username or parts.password:
        raise ValueError("base_url must not contain credentials; use the API key field")
    return value


BaseUrl = Annotated[str, Field(max_length=500), AfterValidator(_clean_url)]


class _Section(BaseModel):
    model_config = ConfigDict(extra="forbid")


class EmbeddingSettings(_Section):
    model: str = Field("BAAI/bge-small-en-v1.5", min_length=1, max_length=200)
    batch_size: int = Field(32, ge=1, le=512)


class RerankerSettings(_Section):
    model: str = Field("cross-encoder/ms-marco-MiniLM-L6-v2", min_length=1, max_length=200)
    # Passages in a batch are padded to the longest one. On a CPU that wasted work outweighs the
    # benefit of larger batches; on a GPU 32 or more is faster.
    batch_size: int = Field(8, ge=1, le=256)


class ChunkingSettings(_Section):
    chunk_size: int = Field(220, ge=40, le=2000, description="Target chunk size in tokens")
    chunk_overlap: int = Field(40, ge=0, le=500, description="Overlap between chunks in tokens")

    @model_validator(mode="after")
    def _overlap_below_size(self) -> ChunkingSettings:
        if self.chunk_overlap > self.chunk_size // 2:
            raise ValueError("chunk_overlap must be at most half of chunk_size")
        return self


class RetrievalSettings(RetrievalParams):
    strategy: Strategy = Strategy.HYBRID_RERANK


class LLMSettings(_Section):
    provider: LLMProviderName = "none"
    model: str = Field("", max_length=200)
    base_url: BaseUrl = "http://127.0.0.1:11434"
    temperature: float = Field(0.1, ge=0, le=2)
    max_tokens: int = Field(768, ge=16, le=16384)
    context_window: int = Field(4096, ge=512, le=1_000_000)
    stream: bool = True
    timeout_seconds: int = Field(180, ge=5, le=3600)
    rewrite_follow_ups: bool = Field(
        True, description="Let the model make follow-up questions stand alone before searching"
    )
    min_relevance: float | None = Field(
        None,
        ge=-100,
        le=100,
        description="Questions whose best passage scores lower are declined. In units of the "
        "reranker. Null uses the value measured for the reranker, or no limit if there is none.",
    )

    @model_validator(mode="after")
    def _room_for_context(self) -> LLMSettings:
        if self.max_tokens >= self.context_window:
            raise ValueError("max_tokens must be smaller than context_window")
        return self


class EvaluationSettings(_Section):
    k_values: list[int] = Field(default_factory=lambda: [1, 3, 5, 10], min_length=1, max_length=8)
    faithfulness_enabled: bool = True
    max_generated_answers: int = Field(
        10, ge=0, le=500, description="How many answers to generate and judge per evaluation run"
    )
    judge_model: str = Field(
        "", max_length=200, description="Model that judges faithfulness; empty uses the chat model"
    )
    benchmark_repeats: int = Field(3, ge=1, le=50)

    @field_validator("k_values")
    @classmethod
    def _clean_k(cls, value: list[int]) -> list[int]:
        if any(k < 1 or k > 100 for k in value):
            raise ValueError("k values must be between 1 and 100")
        return sorted(set(value))


class PrivacySettings(_Section):
    store_conversations: bool | None = Field(
        None, description="Null until the user has chosen; nothing is stored before that"
    )


class RuntimeSettings(_Section):
    embedding: EmbeddingSettings = Field(default_factory=EmbeddingSettings)
    reranker: RerankerSettings = Field(default_factory=RerankerSettings)
    chunking: ChunkingSettings = Field(default_factory=ChunkingSettings)
    retrieval: RetrievalSettings = Field(default_factory=RetrievalSettings)
    llm: LLMSettings = Field(default_factory=LLMSettings)
    evaluation: EvaluationSettings = Field(default_factory=EvaluationSettings)
    privacy: PrivacySettings = Field(default_factory=PrivacySettings)


class SettingsUpdate(_Section):
    """Partial update. Omitted sections keep their values; sent sections replace them."""

    embedding: EmbeddingSettings | None = None
    reranker: RerankerSettings | None = None
    chunking: ChunkingSettings | None = None
    retrieval: RetrievalSettings | None = None
    llm: LLMSettings | None = None
    evaluation: EvaluationSettings | None = None
    privacy: PrivacySettings | None = None
    llm_api_key: SecretStr | None = Field(
        None, description="Write-only. An empty string removes the stored key."
    )


class SettingsResponse(RuntimeSettings):
    llm_api_key_set: bool
    index_stale: bool = Field(description="Rebuilding the library would change it")
    stale_reasons: list[StaleReason] = Field(
        description="What changed since the documents were indexed: the embedding model, the "
        "chunking settings, or the way this version reads documents"
    )
    stale_documents: int = Field(description="Documents that were indexed before the change")
    reset_sections: list[str] = Field(
        description="Saved settings that could not be read, so their defaults are used"
    )
    index_embedding_model: str | None
    unsuited_documents: int = Field(
        description="Documents in a language the chosen embedding model was not made for"
    )
