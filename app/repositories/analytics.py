"""Аналитические запросы.

SQL живёт в sql/queries/*.sql и читается отсюда, а не дублируется строкой
в питоне. Причина простая: те же файлы исполняет psql (sql/03_analytics.sql),
и расхождение между «запросом из задания» и «запросом в проде» невозможно
по построению.
"""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from functools import lru_cache
from pathlib import Path
from typing import Any

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

QUERIES_DIR = Path(__file__).resolve().parents[2] / "sql" / "queries"


@lru_cache(maxsize=8)
def load_query(name: str) -> str:
    path = QUERIES_DIR / f"{name}.sql"
    if not path.is_file():
        raise FileNotFoundError(f"SQL-файл не найден: {path}")
    return path.read_text(encoding="utf-8")


def _jsonify(value: Any) -> Any:
    """Decimal и datetime -> типы, которые переживут сериализацию в Redis."""
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, datetime):
        return value.isoformat()
    return value


class AnalyticsRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def _rows(self, query_name: str, params: dict[str, Any]) -> list[dict]:
        result = await self.session.execute(text(load_query(query_name)), params)
        return [
            {key: _jsonify(value) for key, value in row.items()}
            for row in result.mappings().all()
        ]

    async def top_contractors(
        self, *, period_start: datetime, period_end: datetime, top_n: int
    ) -> list[dict]:
        return await self._rows(
            "top_contractors",
            {
                "period_start": period_start,
                "period_end": period_end,
                "top_n": top_n,
            },
        )

    async def customer_efficiency(self, *, since: datetime) -> list[dict]:
        return await self._rows("customer_efficiency", {"since": since})
