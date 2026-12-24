"""Process-level configuration, read once from the environment.

Two kinds of configuration exist. ``AppConfig`` (this file) needs a restart to change:
paths, limits, devices. ``RuntimeSettings`` (``models/settings.py``) can be changed from the
Settings page and is persisted in SQLite; the environment only provides its initial values.
"""

from __future__ import annotations

from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[3]


class AppConfig(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="RAG_",
        env_file=REPO_ROOT / ".env",
        env_ignore_empty=True,
        extra="ignore",
    )

    host: str = "127.0.0.1"
    port: int = Field(8000, ge=1, le=65535)
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    cors_origins: list[str] = ["http://localhost:3000", "http://127.0.0.1:3000"]
    allowed_hosts: list[str] = ["localhost", "127.0.0.1"]

    data_dir: Path = REPO_ROOT / "data"
    examples_dir: Path = REPO_ROOT / "examples"
    max_upload_mb: int = Field(50, ge=1, le=1024)
    max_files_per_upload: int = Field(20, ge=1, le=200)
    max_pdf_pages: int = Field(2000, ge=1)

    device: Literal["auto", "cpu", "cuda"] = "auto"
    cpu_threads: int = Field(0, ge=0, le=256)
    models_offline: bool = False

    embedding_model: str = "BAAI/bge-small-en-v1.5"
    reranker_model: str = "cross-encoder/ms-marco-MiniLM-L6-v2"

    llm_provider: Literal["none", "ollama", "openai"] = "none"
    llm_model: str = ""
    llm_base_url: str = "http://127.0.0.1:11434"
    llm_api_key: SecretStr | None = None

    @property
    def documents_dir(self) -> Path:
        return self.data_dir / "documents"

    @property
    def indexes_dir(self) -> Path:
        return self.data_dir / "indexes"

    @property
    def evaluation_dir(self) -> Path:
        return self.data_dir / "evaluation"

    @property
    def benchmarks_dir(self) -> Path:
        return self.data_dir / "benchmarks"

    @property
    def database_path(self) -> Path:
        return self.data_dir / "rag.db"

    @property
    def max_upload_bytes(self) -> int:
        return self.max_upload_mb * 1024 * 1024

    def ensure_directories(self) -> None:
        for path in (
            self.documents_dir,
            self.indexes_dir,
            self.evaluation_dir,
            self.benchmarks_dir,
        ):
            path.mkdir(parents=True, exist_ok=True)
