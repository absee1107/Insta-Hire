"""Shared API response envelopes."""

from __future__ import annotations

from typing import Any, Generic, TypeVar

from pydantic import BaseModel

T = TypeVar("T")


class ErrorResponse(BaseModel):
    """Consistent API error envelope."""

    code: str
    message: str
    details: Any = None


class PaginatedResponse(BaseModel, Generic[T]):
    """Consistent paginated list envelope."""

    items: list[T]
    total: int
    page: int
    size: int
