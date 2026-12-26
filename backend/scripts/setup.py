"""First-time setup: create the database and indexes and download the models."""

from __future__ import annotations

from app.core.config import AppConfig
from app.core.container import Container
from app.core.logging import configure_logging


def main() -> None:
    config = AppConfig()
    configure_logging(config.log_level)
    container = Container(config)
    container.index.open()
    container.index.repair()
    print(f"Database:  {config.database_path}")
    print(f"Indexes:   {config.indexes_dir} ({len(container.index)} chunks)")
    print(f"Device:    {container.models.device}")
    settings = container.settings.current
    container.models.embedder(settings.embedding.model)
    print(f"Embedding: {settings.embedding.model}")
    container.models.reranker(settings.reranker.model)
    print(f"Reranker:  {settings.reranker.model}")
    container.database.dispose()


if __name__ == "__main__":
    main()
