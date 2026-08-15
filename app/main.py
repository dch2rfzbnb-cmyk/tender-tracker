"""Точка входа FastAPI."""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from redis.asyncio import Redis
from sqlalchemy.exc import IntegrityError

from app.api.routers import analytics, health, tenders
from app.core.config import get_settings
from app.core.errors import DomainError
from app.db.session import dispose_engine
from app.services.cache import AnalyticsCache

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)-8s %(name)s: %(message)s",
)
logger = logging.getLogger("app")


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()

    redis: Redis | None = None
    try:
        redis = Redis.from_url(str(settings.redis_url), decode_responses=True)
        await redis.ping()
        logger.info("Redis подключён")
    except Exception as exc:  # noqa: BLE001
        # Сознательно не падаем: кэш — необязательная зависимость.
        logger.warning("Redis недоступен, работаем без кэша: %s", exc)
        redis = None

    app.state.analytics_cache = AnalyticsCache(redis, settings.analytics_cache_ttl)

    yield

    if redis is not None:
        await redis.aclose()
    await dispose_engine()


def create_app() -> FastAPI:
    settings = get_settings()

    app = FastAPI(
        title="Tender Tracker",
        version="1.0.0",
        summary="Микросервис трекинга статусов тендеров с журналом аудита",
        description=(
            "Тестовое задание: задания 6 (микросервис), 4 (схема БД и "
            "аналитика) и 9 (Docker / CI). Подробности — в SOLUTION.md."
        ),
        lifespan=lifespan,
        debug=settings.debug,
    )

    app.include_router(health.router)
    app.include_router(tenders.router, prefix=settings.api_prefix)
    app.include_router(analytics.router, prefix=settings.api_prefix)

    @app.exception_handler(DomainError)
    async def domain_error_handler(_: Request, exc: DomainError) -> JSONResponse:
        """Доменные ошибки -> предсказуемое тело ответа.

        Клиенту всегда возвращается одна и та же форма {code, message,
        details}, поэтому фронтенд может разбирать ошибки машинно,
        а не по тексту сообщения.
        """
        return JSONResponse(
            status_code=exc.http_status,
            content={
                "code": exc.code,
                "message": exc.message,
                "details": exc.details,
            },
        )

    @app.exception_handler(IntegrityError)
    async def integrity_error_handler(_: Request, exc: IntegrityError) -> JSONResponse:
        """Нарушение инварианта БД -> 409, без утечки текста SQL наружу.

        Проверки в сервисе и CHECK-и в схеме дублируют друг друга намеренно:
        сервис даёт понятное сообщение, БД гарантирует, что мимо неё
        некорректные данные не пройдут даже при гонке.
        """
        logger.warning("Нарушение ограничения БД: %s", exc.orig)
        return JSONResponse(
            status_code=409,
            content={
                "code": "integrity_error",
                "message": "Операция нарушает ограничения целостности данных",
                "details": {},
            },
        )

    return app


app = create_app()
