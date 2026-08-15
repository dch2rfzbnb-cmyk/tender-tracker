from __future__ import annotations

from fastapi import APIRouter, Response, status
from sqlalchemy import text

from app.api.deps import CacheDep, SessionDep

router = APIRouter(tags=["health"])


@router.get("/health/live", summary="Liveness: процесс жив")
async def live() -> dict[str, str]:
    return {"status": "ok"}


@router.get(
    "/health/ready",
    summary="Readiness: зависимости доступны",
    description=(
        "Разделение liveness/readiness намеренное: оркестратор не должен "
        "перезапускать здоровый контейнер из-за недоступной БД — он должен "
        "лишь убрать его из балансировки."
    ),
)
async def ready(session: SessionDep, cache: CacheDep, response: Response) -> dict:
    checks: dict[str, bool] = {}

    try:
        await session.execute(text("SELECT 1"))
        checks["database"] = True
    except Exception:  # noqa: BLE001 — здесь важен сам факт недоступности
        checks["database"] = False

    checks["cache"] = await cache.ping()

    # БД обязательна, кэш — нет: без Redis сервис работает медленнее,
    # но корректно, поэтому в readiness он не влияет на итог.
    ok = checks["database"]
    response.status_code = (
        status.HTTP_200_OK if ok else status.HTTP_503_SERVICE_UNAVAILABLE
    )
    return {"status": "ok" if ok else "degraded", "checks": checks}
