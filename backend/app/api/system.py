"""Health, statistics, settings and index maintenance."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter
from pydantic import BaseModel

from app import __version__
from app.api.dependencies import Services
from app.api.errors import ErrorResponse
from app.core.container import Container
from app.core.errors import LLMNotConfiguredError
from app.models.runs import RunSummary
from app.models.settings import SettingsResponse, SettingsUpdate

router = APIRouter(prefix="/api", tags=["system"])


class HealthResponse(BaseModel):
    status: str
    version: str
    device: str
    indexed_chunks: int
    loaded_models: dict[str, list[str]]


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


class RebuildResponse(BaseModel):
    documents: int


def _settings_response(services: Container) -> SettingsResponse:
    current = services.settings.current
    indexed_with = services.index.embedding_model
    return SettingsResponse(
        **current.model_dump(),
        llm_api_key_set=services.settings.api_key() is not None,
        index_stale=indexed_with is not None and indexed_with != current.embedding.model,
        index_embedding_model=indexed_with,
    )


@router.get("/health")
def health(services: Services) -> HealthResponse:
    return HealthResponse(
        status="ok",
        version=__version__,
        device=services.models.device,
        indexed_chunks=len(services.index),
        loaded_models=services.models.loaded(),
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
        index_stale=indexed_with is not None and indexed_with != settings.embedding.model,
        reranker_model=settings.reranker.model,
        default_strategy=settings.retrieval.strategy.value,
        llm=LLMInfo(provider=settings.llm.provider, model=settings.llm.model or None),
        latest_evaluation=services.runs.latest("evaluation"),
        latest_benchmark=services.runs.latest("benchmark"),
    )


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
async def check_llm(services: Services) -> LLMCheckResponse:
    """Contact the configured LLM server and list its models."""
    try:
        provider = services.provider_factory()
    except LLMNotConfiguredError as error:
        settings = services.settings.current.llm
        if settings.provider == "none":
            return LLMCheckResponse(
                configured=False,
                reachable=False,
                model_available=None,
                models=[],
                message=error.message,
            )
        # A provider without a model: still list what the server offers.
        from app.generation.providers.ollama import OllamaProvider
        from app.generation.providers.openai_compatible import OpenAICompatibleProvider

        provider = (
            OllamaProvider(services.http, settings.base_url, "")
            if settings.provider == "ollama"
            else OpenAICompatibleProvider(
                services.http, settings.base_url, "", services.settings.api_key()
            )
        )
    status = await provider.check()
    return LLMCheckResponse(
        configured=bool(provider.model),
        reachable=status.reachable,
        model_available=status.model_available,
        models=status.models,
        message=status.message,
    )


@router.post("/index/rebuild", status_code=202, responses={409: {"model": ErrorResponse}})
async def rebuild_index(services: Services) -> RebuildResponse:
    """Reprocess every document with the saved embedding and chunking settings. The current
    index keeps answering until the new one is complete."""
    return RebuildResponse(documents=services.ingestion.rebuild())
