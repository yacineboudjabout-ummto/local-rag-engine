"""Application errors. Each maps to one HTTP status and a stable machine-readable code."""

from __future__ import annotations

from typing import Any


class AppError(Exception):
    status_code = 500
    code = "internal_error"

    def __init__(self, message: str, *, details: Any = None) -> None:
        super().__init__(message)
        self.message = message
        self.details = details


class NotFoundError(AppError):
    status_code = 404
    code = "not_found"


class ConflictError(AppError):
    status_code = 409
    code = "conflict"


class InvalidInputError(AppError):
    status_code = 422
    code = "invalid_input"


class UnsupportedFileError(AppError):
    status_code = 415
    code = "unsupported_file"


class PayloadTooLargeError(AppError):
    status_code = 413
    code = "payload_too_large"


class ModelUnavailableError(AppError):
    """An embedding or reranking model could not be loaded."""

    status_code = 503
    code = "model_unavailable"


class LLMNotConfiguredError(AppError):
    status_code = 409
    code = "llm_not_configured"


class LLMError(AppError):
    """The configured LLM provider failed or could not be reached."""

    status_code = 502
    code = "llm_error"


class ExtractionError(AppError):
    """A document was accepted but no usable text could be read from it."""

    status_code = 422
    code = "extraction_failed"
