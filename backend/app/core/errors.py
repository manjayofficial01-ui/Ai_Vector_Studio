"""Structured, typed API errors."""

from __future__ import annotations

from typing import Any

from fastapi import Request
from fastapi.responses import JSONResponse


class AppError(Exception):
    status_code = 400
    code = "app_error"

    def __init__(self, message: str, details: dict[str, Any] | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.details = details or {}

    def payload(self) -> dict[str, Any]:
        return {
            "error": {
                "code": self.code,
                "message": self.message,
                "details": self.details,
            }
        }


class ValidationError(AppError):
    status_code = 422
    code = "validation_error"


class NotFoundError(AppError):
    status_code = 404
    code = "not_found"


class UnsafeContentError(AppError):
    status_code = 422
    code = "unsafe_content"


class ProviderError(AppError):
    status_code = 502
    code = "provider_error"


class CancelledError(AppError):
    status_code = 409
    code = "cancelled"


class RateLimitError(AppError):
    status_code = 429
    code = "rate_limited"


async def app_error_handler(_: Request, exc: AppError) -> JSONResponse:
    headers = {}
    if isinstance(exc, RateLimitError):
        headers["Retry-After"] = str(exc.details.get("retry_after", 2))
    return JSONResponse(
        status_code=exc.status_code, content=exc.payload(), headers=headers
    )
