"""Structured domain exceptions and FastAPI error envelope helpers."""

from typing import Any, Dict, Optional


class ArthaError(Exception):
    """Base application exception mapped to a structured HTTP JSON error response."""

    status_code: int = 400
    error_code: str = "ARTHA_ERROR"

    def __init__(
        self,
        message: str,
        *,
        status_code: Optional[int] = None,
        error_code: Optional[str] = None,
        details: Optional[Dict[str, Any]] = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        if status_code is not None:
            self.status_code = status_code
        if error_code is not None:
            self.error_code = error_code
        self.details = details or {}


class ResourceNotFoundError(ArthaError, LookupError):
    status_code = 404
    error_code = "NOT_FOUND"


class ValidationDomainError(ArthaError, ValueError):
    status_code = 400
    error_code = "VALIDATION_ERROR"


class ConflictError(ArthaError, ValueError):
    status_code = 409
    error_code = "CONFLICT"


class OutOfStockError(ConflictError):
    error_code = "OUT_OF_STOCK"


class SessionClosedError(ConflictError):
    error_code = "SESSION_CLOSED"


class ConcurrentModificationError(ConflictError):
    error_code = "CONCURRENT_MODIFICATION"


class DuplicateSubmissionError(ConflictError):
    error_code = "DUPLICATE_SUBMISSION"


class FinancialGuardrailError(ArthaError, ValueError):
    status_code = 422
    error_code = "GUARDRAIL_VIOLATION"
