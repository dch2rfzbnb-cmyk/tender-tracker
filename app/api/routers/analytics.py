from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Annotated, Any

from fastapi import APIRouter, Query, Response

from app.api.deps import CacheDep, SessionDep
from app.repositories.analytics import AnalyticsRepository

router = APIRouter(prefix="/analytics", tags=["analytics"])


def _previous_month_bounds(now: datetime) -> tuple[datetime, datetime]:
    """Границы предыдущего календарного месяца в UTC."""
    month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    prev_end = month_start
    prev_start = (month_start - timedelta(days=1)).replace(day=1)
    return prev_start, prev_end


@router.get(
    "/top-contractors",
    summary="Топ-N исполнителей по сумме выигранных тендеров за период",
    description=(
        "Реализация первого аналитического запроса из sql/queries/top_contractors.sql. "
        "По умолчанию период — предыдущий календарный месяц."
    ),
)
async def top_contractors(
    session: SessionDep,
    cache: CacheDep,
    response: Response,
    top_n: Annotated[int, Query(ge=1, le=50)] = 3,
    period_start: datetime | None = None,
    period_end: datetime | None = None,
) -> list[dict[str, Any]]:
    default_start, default_end = _previous_month_bounds(datetime.now(UTC))
    start = period_start or default_start
    end = period_end or default_end

    key = f"analytics:top_contractors:{start.isoformat()}:{end.isoformat()}:{top_n}"
    repo = AnalyticsRepository(session)

    value, hit = await cache.get_or_set(
        key,
        lambda: repo.top_contractors(period_start=start, period_end=end, top_n=top_n),
    )
    response.headers["X-Cache"] = "HIT" if hit else "MISS"
    return value


@router.get(
    "/customer-efficiency",
    summary="Рейтинг заказчиков по эффективности закупок",
    description=(
        "Реализация второго аналитического запроса из "
        "sql/queries/customer_efficiency.sql."
    ),
)
async def customer_efficiency(
    session: SessionDep,
    cache: CacheDep,
    response: Response,
    months: Annotated[int, Query(ge=1, le=60)] = 12,
) -> list[dict[str, Any]]:
    since = datetime.now(UTC) - timedelta(days=30 * months)
    key = f"analytics:customer_efficiency:{months}:{since.date().isoformat()}"
    repo = AnalyticsRepository(session)

    value, hit = await cache.get_or_set(
        key, lambda: repo.customer_efficiency(since=since)
    )
    response.headers["X-Cache"] = "HIT" if hit else "MISS"
    return value
