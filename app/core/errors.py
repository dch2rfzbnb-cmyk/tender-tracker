"""Доменные исключения и их отображение в HTTP.

Доменный слой не знает про HTTP: он бросает свои исключения, а обработчик
в app/main.py переводит их в коды ответа. Благодаря этому сервисы можно
переиспользовать из CLI или воркера без переписывания обработки ошибок.
"""

from __future__ import annotations


class DomainError(Exception):
    """Базовая ошибка предметной области."""

    code = "domain_error"
    http_status = 400

    def __init__(self, message: str, *, details: dict | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.details = details or {}


class NotFoundError(DomainError):
    code = "not_found"
    http_status = 404


class ConflictError(DomainError):
    """Состояние ресурса не позволяет выполнить операцию."""

    code = "conflict"
    http_status = 409


class InvalidTransitionError(ConflictError):
    code = "invalid_status_transition"
    http_status = 409


class ValidationError(DomainError):
    code = "validation_error"
    http_status = 422
