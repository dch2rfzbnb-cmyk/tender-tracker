"""Декларативная база SQLAlchemy 2.0."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from sqlalchemy import BigInteger, DateTime, Numeric
from sqlalchemy.orm import DeclarativeBase, MappedAsDataclass


class Base(DeclarativeBase):
    """Общий предок моделей.

    type_annotation_map фиксирует соответствие питоновских типов колонкам,
    чтобы в моделях не приходилось каждый раз повторять Numeric(18, 2)
    и рисковать разъездом с DDL из sql/01_schema.sql.
    """

    type_annotation_map = {
        int: BigInteger,
        Decimal: Numeric(18, 2),
        datetime: DateTime(timezone=True),
    }


__all__ = ["Base", "MappedAsDataclass"]
