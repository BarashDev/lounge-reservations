import logging
from dataclasses import dataclass

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.api.schemas import ErrorResponse
from app.services.errors import (
    IdempotencyConflict,
    InsufficientCapacity,
    ReservationError,
    UnknownQuota,
)

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class ErrorSpec:
    status: int
    code: str
    message: str


RESERVATION_ERRORS: dict[type[ReservationError], ErrorSpec] = {
    IdempotencyConflict: ErrorSpec(
        status=409,
        code="idempotency_conflict",
        message="Idempotency-Key was already used with different parameters",
    ),
    InsufficientCapacity: ErrorSpec(
        status=409,
        code="insufficient_capacity",
        message="Not enough remaining capacity in the quota",
    ),
    UnknownQuota: ErrorSpec(status=404, code="unknown_quota", message="Quota not found"),
}

HTTP_ERROR_CODES = {
    400: "invalid_request",  # тело запроса не разобрано как JSON
    404: "not_found",
    405: "method_not_allowed",
}


def register_exception_handlers(*, app: FastAPI) -> None:
    app.add_exception_handler(exc_class_or_status_code=ReservationError, handler=_reservation_error)
    app.add_exception_handler(exc_class_or_status_code=RequestValidationError, handler=_validation_error)
    app.add_exception_handler(exc_class_or_status_code=StarletteHTTPException, handler=_http_error)
    app.add_exception_handler(exc_class_or_status_code=Exception, handler=_unexpected_error)


def _error_response(*, status: int, code: str, message: str) -> JSONResponse:
    body = ErrorResponse(code=code, message=message)
    return JSONResponse(status_code=status, content=body.model_dump())


async def _reservation_error(_: Request, exc: ReservationError) -> JSONResponse:
    spec = RESERVATION_ERRORS[type(exc)]
    return _error_response(status=spec.status, code=spec.code, message=spec.message)


async def _validation_error(_: Request, exc: RequestValidationError) -> JSONResponse:
    problems = "; ".join(
        f"{'.'.join(str(part) for part in error['loc'])}: {error['msg']}"
        for error in exc.errors()
    )
    return _error_response(status=400, code="invalid_request", message=problems)


async def _http_error(_: Request, exc: StarletteHTTPException) -> JSONResponse:
    code = HTTP_ERROR_CODES.get(exc.status_code, "http_error")
    return _error_response(status=exc.status_code, code=code, message=str(exc.detail))


async def _unexpected_error(_: Request, exc: Exception) -> JSONResponse:
    logger.exception("Unhandled error", exc_info=exc)
    return _error_response(status=500, code="internal_error", message="Internal server error")
