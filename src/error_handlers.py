"""Единственное место, где исключения превращаются в HTTP-ответы."""

import logging
from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException

from src.errors import (
    ConflictError,
    DomainError,
    ErrorDetail,
    ForbiddenError,
    InvalidRequestError,
    NotFoundError,
    RuleViolationError,
    UnauthorizedError,
)

logger = logging.getLogger(__name__)

STATUS_CODES = [
    (InvalidRequestError, 400),
    (UnauthorizedError, 401),
    (ForbiddenError, 403),
    (NotFoundError, 404),
    (ConflictError, 409),
    (RuleViolationError, 422),
]

# Типы ошибок pydantic -> коды из контракта
ISSUES = {
    "missing": "required",
    "greater_than_equal": "minimum",
    "string_too_short": "minimum",
    "less_than_equal": "maximum",
    "string_too_long": "maximum",
    "enum": "enum",
    "literal_error": "enum",
}


def error_response(
    status_code: int,
    code: str,
    message: str,
    details: list[ErrorDetail] | None = None,
    cause: Exception | None = None,
) -> JSONResponse:
    """По request_id из ответа можно найти запись в логе."""
    request_id = f"req_{uuid4().hex[:8]}"
    if cause is None:
        logger.info("%s: %s %s", request_id, status_code, code)
    else:
        logger.error("%s: необработанная ошибка", request_id, exc_info=cause)
    return JSONResponse(
        status_code=status_code,
        content={
            "error": {
                "code": code,
                "message": message,
                "details": [vars(detail) for detail in details or []],
                "request_id": request_id,
            }
        },
        headers={"WWW-Authenticate": "Bearer"} if status_code == 401 else None,
    )


def field_path(location: tuple) -> str:
    """('body', 'items', 0, 'name') -> 'items[0].name'"""
    path = ""
    for part in location[1:]:
        if isinstance(part, int):
            path += f"[{part}]"
        else:
            path += f".{part}" if path else part
    return path


async def handle_domain_error(request: Request, error: DomainError) -> JSONResponse:
    for error_class, status_code in STATUS_CODES:
        if isinstance(error, error_class):
            return error_response(status_code, error.code, error.message, error.details)
    return await handle_unexpected_error(request, error)


async def handle_validation_error(request: Request, error: RequestValidationError) -> JSONResponse:
    details = [
        ErrorDetail(
            field=field_path(item["loc"]),
            issue=ISSUES.get(item["type"], "format"),
            message=item["msg"],
        )
        for item in error.errors()
    ]
    return error_response(422, "VALIDATION_ERROR", "Некорректные данные запроса", details)


async def handle_http_error(request: Request, error: HTTPException) -> JSONResponse:
    """Ошибки самого фреймворка: неизвестный адрес, неподдерживаемый метод."""
    if error.status_code == 404:
        return error_response(404, "NOT_FOUND", "Адрес не найден")
    return error_response(error.status_code, "INVALID_REQUEST", "Запрос не может быть обработан")


async def handle_unexpected_error(request: Request, error: Exception) -> JSONResponse:
    return error_response(500, "INTERNAL_ERROR", "Внутренняя ошибка сервиса", cause=error)


def register_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(DomainError, handle_domain_error)
    app.add_exception_handler(RequestValidationError, handle_validation_error)
    app.add_exception_handler(HTTPException, handle_http_error)
    app.add_exception_handler(Exception, handle_unexpected_error)
