"""Health, statistics, settings and index maintenance."""

from __future__ import annotations

import re
from typing import Any, Literal

from fastapi import APIRouter
from pydantic import BaseModel, Field

from app import __version__
from app.api.dependencies import Services
from app.api.errors import ErrorResponse
from app.core.container import Container
from app.core.language import detect_language
from app.generation.providers.base import LLMProvider
from app.generation.providers.ollama import OllamaProvider
from app.generation.providers.openai_compatible import OpenAICompatibleProvider
from app.models.documents import Suggestion
from app.models.runs import RunSummary
from app.models.settings import BaseUrl, LLMProviderName, SettingsResponse, SettingsUpdate

router = APIRouter(prefix="/api", tags=["system"])


class Preparing(BaseModel):
    done: int
    total: int


class HealthResponse(BaseModel):
    status: str
    version: str
    device: str = Field(description="cpu or cuda; auto until the first model is loaded")
    indexed_chunks: int
    loaded_models: dict[str, list[str]]
    preparing: Preparing | None = Field(
        description="Passages whose lost vectors are being made again. Search is incomplete so far."
    )


class LLMInfo(BaseModel):
    provider: str
    model: str | None


class StatsResponse(BaseModel):
    documents: int
    documents_by_status: dict[str, int]
    chunks: int
    queries: dict[str, Any]
    embedding_model: str
    index_stale: bool
    reranker_model: str
    default_strategy: str
    llm: LLMInfo
    latest_evaluation: RunSummary | None
    latest_benchmark: RunSummary | None


class LLMCheckResponse(BaseModel):
    configured: bool
    reachable: bool
    model_available: bool | None
    models: list[str]
    message: str | None


class LLMCandidate(BaseModel):
    provider: LLMProviderName
    base_url: BaseUrl


class SearchModel(BaseModel):
    role: Literal["embedding", "reranker"]
    name: str
    cached: bool = Field(description="On this computer, so no download is needed")
    loaded: bool


class RebuildResponse(BaseModel):
    documents: int


_ENGLISH_ONLY = re.compile(r"-en(?:-|$)", re.IGNORECASE)


def _unsuited_documents(services: Container) -> int:
    if not _ENGLISH_ONLY.search(services.settings.current.embedding.model):
        return 0
    found = map(detect_language, services.chunks.openings())
    return sum(language not in (None, "en") for language in found)


def _settings_response(services: Container) -> SettingsResponse:
    current = services.settings.current
    reasons, affected = services.ingestion.stale()
    return SettingsResponse(
        **current.model_dump(),
        llm_api_key_set=services.settings.api_key() is not None,
        index_stale=bool(reasons),
        stale_reasons=reasons,
        stale_documents=affected,
        reset_sections=services.settings.reset_sections,
        index_embedding_model=services.index.embedding_model,
        unsuited_documents=_unsuited_documents(services),
    )


@router.get("/health")
def health(services: Services) -> HealthResponse:
    pending = services.index.pending
    return HealthResponse(
        status="ok",
        version=__version__,
        device=services.models.known_device,
        indexed_chunks=len(services.index),
        loaded_models=services.models.loaded(),
        preparing=Preparing(done=pending[0], total=pending[1]) if pending else None,
    )


@router.get("/stats")
def stats(services: Services) -> StatsResponse:
    settings = services.settings.current
    counts = services.documents.counts()
    indexed_with = services.index.embedding_model
    return StatsResponse(
        documents=sum(counts.values()),
        documents_by_status=counts,
        chunks=len(services.index),
        queries=services.query_log.summary(),
        embedding_model=indexed_with or settings.embedding.model,
        index_stale=bool(services.ingestion.stale()[0]),
        reranker_model=settings.reranker.model,
        default_strategy=settings.retrieval.strategy.value,
        llm=LLMInfo(provider=settings.llm.provider, model=settings.llm.model or None),
        latest_evaluation=services.runs.latest("evaluation"),
        latest_benchmark=services.runs.latest("benchmark"),
    )


@router.get("/models")
def search_models(services: Services) -> list[SearchModel]:
    """The two models the search needs."""
    settings = services.settings.current
    loaded = {name for names in services.models.loaded().values() for name in names}
    return [
        SearchModel(
            role=role, name=name, cached=services.models.cached(name), loaded=name in loaded
        )
        for role, name in (
            ("embedding", settings.embedding.model),
            ("reranker", settings.reranker.model),
        )
    ]


@router.get("/settings")
def get_settings(services: Services) -> SettingsResponse:
    """Current settings. The API key is never returned, only whether one is stored."""
    return _settings_response(services)


@router.put("/settings", responses={422: {"model": ErrorResponse}})
def update_settings(change: SettingsUpdate, services: Services) -> SettingsResponse:
    """Replace the sections that are sent. Changing the LLM address removes the stored API key
    unless a new one is sent with it."""
    services.settings.update(change)
    return _settings_response(services)


@router.post("/settings/llm/check")
async def check_llm(services: Services, candidate: LLMCandidate | None = None) -> LLMCheckResponse:
    """Contact a language model server and list its models: the saved one, or one that is only
    being tried. A saved API key is sent to nobody but the server it was saved for."""
    saved = services.settings.current.llm
    kind = candidate.provider if candidate else saved.provider
    address = candidate.base_url if candidate else saved.base_url
    if kind == "none":
        return LLMCheckResponse(
            configured=False,
            reachable=False,
            model_available=None,
            models=[],
            message="No LLM is configured. Choose Ollama or an OpenAI-compatible server.",
        )
    model = saved.model if (kind, address) == (saved.provider, saved.base_url) else ""
    key = services.settings.api_key() if address == saved.base_url else None
    provider: LLMProvider = (
        OllamaProvider(services.http, address, model)
        if kind == "ollama"
        else OpenAICompatibleProvider(services.http, address, model, key)
    )
    status = await provider.check()
    return LLMCheckResponse(
        configured=bool(provider.model),
        reachable=status.reachable,
        model_available=status.model_available,
        models=status.models,
        message=status.message,
    )


@router.get("/suggestions")
def suggestions(services: Services) -> list[Suggestion]:
    """Topics from the headings of the library. No model is asked, so they are always true."""
    return [
        Suggestion(document=title, section=section)
        for title, section in services.chunks.topics(limit=4)
    ]


@router.post("/index/rebuild", status_code=202, responses={409: {"model": ErrorResponse}})
async def rebuild_index(services: Services) -> RebuildResponse:
    """Reprocess every document with the saved embedding and chunking settings. The current
    index keeps answering until the new one is complete."""
    return RebuildResponse(documents=services.ingestion.rebuild())
