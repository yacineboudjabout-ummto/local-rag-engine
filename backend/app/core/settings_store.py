"""Runtime settings: environment defaults overlaid with what was saved in the app."""

from __future__ import annotations

import logging
import threading

from pydantic import ValidationError

from app.core.config import AppConfig
from app.database.repositories import SettingsRepository
from app.models.settings import (
    EmbeddingSettings,
    LLMSettings,
    RerankerSettings,
    RuntimeSettings,
    SettingsUpdate,
)

logger = logging.getLogger(__name__)

_SETTINGS_KEY = "runtime"
_API_KEY = "llm_api_key"


class SettingsStore:
    def __init__(self, repository: SettingsRepository, config: AppConfig) -> None:
        self._repository = repository
        self._config = config
        self._lock = threading.Lock()
        # Sections whose saved values could not be used, so the interface can say so.
        self.reset_sections: list[str] = []
        self._current = self._load()

    @property
    def current(self) -> RuntimeSettings:
        """An immutable-by-convention snapshot; updates replace the object."""
        return self._current

    def api_key(self) -> str | None:
        """For outgoing LLM requests only. Never put this in a response or a log line."""
        if stored := self._repository.get(_API_KEY):
            return str(stored)
        configured = self._config.llm_api_key
        # The key from .env belongs to the server named in .env, not to one entered later.
        if configured and self._current.llm.base_url == self._config.llm_base_url.rstrip("/"):
            return configured.get_secret_value() or None
        return None

    def update(self, change: SettingsUpdate) -> RuntimeSettings:
        with self._lock:
            sections = {
                name: value
                for name in RuntimeSettings.model_fields
                if (value := getattr(change, name)) is not None
            }
            updated = self._current.model_copy(update=sections)
            if change.llm_api_key is not None:
                if secret := change.llm_api_key.get_secret_value().strip():
                    self._repository.set(_API_KEY, secret)
                else:
                    self._repository.delete(_API_KEY)
            elif updated.llm.base_url != self._current.llm.base_url:
                # A saved key must not be sent to a different server.
                self._repository.delete(_API_KEY)
            self._repository.set(_SETTINGS_KEY, updated.model_dump(mode="json"))
            self.reset_sections = []
            self._current = updated
            return updated

    def _defaults(self) -> RuntimeSettings:
        return RuntimeSettings(
            embedding=EmbeddingSettings(model=self._config.embedding_model),
            reranker=RerankerSettings(model=self._config.reranker_model),
            llm=LLMSettings(
                provider=self._config.llm_provider,
                model=self._config.llm_model,
                base_url=self._config.llm_base_url,
            ),
        )

    def _load(self) -> RuntimeSettings:
        """Each section stands for itself: a value that another version wrote and this one does
        not accept must not cost the settings that are fine."""
        stored = self._repository.get(_SETTINGS_KEY)
        current = self._defaults()
        if not isinstance(stored, dict):
            return current
        for name in RuntimeSettings.model_fields:
            values = stored.get(name)
            if not isinstance(values, dict):
                continue
            section = type(getattr(current, name))
            known = {key: value for key, value in values.items() if key in section.model_fields}
            try:
                current = current.model_copy(update={name: section.model_validate(known)})
            except ValidationError:
                logger.warning("The saved %s settings are invalid; the defaults are used", name)
                self.reset_sections.append(name)
        return current
