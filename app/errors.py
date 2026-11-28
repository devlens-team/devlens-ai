"""Tum hatalar kontrattaki Error govdesiyle doner: {"error": {code, message, retryable}}."""
import logging
from typing import Literal

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException

logger = logging.getLogger(__name__)

ErrorCode = Literal["invalid_request", "model_error", "timeout", "rate_limited", "internal"]

_MAX_MESSAGE_LENGTH = 500


class ApiError(Exception):
    def __init__(self, status_code: int, code: ErrorCode, message: str, retryable: bool):
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message
        self.retryable = retryable


def _error_response(status_code: int, code: ErrorCode, message: str, retryable: bool) -> JSONResponse:
    body = {"error": {"code": code, "message": message[:_MAX_MESSAGE_LENGTH], "retryable": retryable}}
    return JSONResponse(status_code=status_code, content=body)


def register_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(ApiError)
    async def handle_api_error(request: Request, exc: ApiError):
        return _error_response(exc.status_code, exc.code, exc.message, exc.retryable)

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(request: Request, exc: RequestValidationError):
        # Gelen degerler (PR kodu) mesaja konmaz, yalnizca alan adi ve neden yazilir.
        details = "; ".join(
            f"{'.'.join(str(part) for part in error['loc'])}: {error['msg']}" for error in exc.errors()
        )
        return _error_response(422, "invalid_request", details, False)

    @app.exception_handler(HTTPException)
    async def handle_http_error(request: Request, exc: HTTPException):
        code = "invalid_request" if exc.status_code < 500 else "internal"
        return _error_response(exc.status_code, code, str(exc.detail), False)

    @app.exception_handler(Exception)
    async def handle_unexpected_error(request: Request, exc: Exception):
        logger.error("Beklenmeyen hata: %s", type(exc).__name__, exc_info=exc)
        return _error_response(500, "internal", "Beklenmeyen bir hata olustu", False)
