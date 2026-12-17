"""Доменные исключения. Про HTTP здесь ничего не известно."""

from dataclasses import dataclass


@dataclass
class ErrorDetail:
    field: str
    issue: str
    message: str


class DomainError(Exception):
    def __init__(self, message: str, code: str, details: list[ErrorDetail] | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.code = code
        self.details = details or []


class InvalidRequestError(DomainError):
    def __init__(self, message: str) -> None:
        super().__init__(message, "INVALID_REQUEST")


class UnauthorizedError(DomainError):
    def __init__(self, message: str) -> None:
        super().__init__(message, "UNAUTHORIZED")


class ForbiddenError(DomainError):
    def __init__(self, message: str) -> None:
        super().__init__(message, "FORBIDDEN")


class NotFoundError(DomainError):
    def __init__(self, message: str) -> None:
        super().__init__(message, "NOT_FOUND")


class ConflictError(DomainError):
    """Запрос корректен, но текущее состояние не позволяет его выполнить."""


class SlotTakenError(ConflictError):
    def __init__(self) -> None:
        super().__init__("Это время уже занято", "SLOT_TAKEN")


class RuleViolationError(DomainError):
    """Значения в запросе нарушают бизнес-правило."""
