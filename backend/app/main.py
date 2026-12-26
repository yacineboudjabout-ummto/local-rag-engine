"""Application factory and server entry point."""

from __future__ import annotations

from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.trustedhost import TrustedHostMiddleware

from app import __version__
from app.api import chat, collections, conversations, documents, retrieval, runs, system
from app.api.errors import register_error_handlers
from app.api.middleware import BodyLimitMiddleware, RequestLogMiddleware
from app.core.config import AppConfig
from app.core.container import Container
from app.core.logging import configure_logging

_JSON_LIMIT = 2 * 1024 * 1024


def create_app(
    config: AppConfig | None = None,
    container_factory: Callable[[AppConfig], Container] = Container,
) -> FastAPI:
    config = config or AppConfig()
    configure_logging(config.log_level)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        container = container_factory(config)
        app.state.container = container
        await container.start()
        try:
            yield
        finally:
            await container.stop()

    app = FastAPI(
        title="Local RAG Engine",
        version=__version__,
        description="Hybrid search, cited answers and retrieval evaluation, all on your machine.",
        lifespan=lifespan,
    )
    register_error_handlers(app)
    for router in (
        documents.router,
        retrieval.router,
        chat.router,
        conversations.router,
        collections.router,
        runs.evaluation_router,
        runs.benchmark_router,
        system.router,
    ):
        app.include_router(router)

    # The last one added runs first.
    app.add_middleware(
        BodyLimitMiddleware,
        default_limit=_JSON_LIMIT,
        upload_limit=config.max_upload_bytes * config.max_files_per_upload + _JSON_LIMIT,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=config.cors_origins,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        allow_headers=["Content-Type"],
        expose_headers=["X-Request-ID", "Content-Disposition"],
    )
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=config.allowed_hosts)
    app.add_middleware(RequestLogMiddleware)
    return app


def main() -> None:
    import uvicorn

    config = AppConfig()
    uvicorn.run(
        create_app(config),
        host=config.host,
        port=config.port,
        log_config=None,
        # Open event streams would otherwise hold up a restart indefinitely.
        timeout_graceful_shutdown=10,
    )


if __name__ == "__main__":
    main()
