"""Зависимости FastAPI."""

from __future__ import annotations

from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import Depends, Header, HTTPException, Query, Request
from fastapi import status as http_status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.db.session import get_session_factory
from app.services.cache import AnalyticsCache


async def get_session() -> AsyncIterator[AsyncSession]:
    """Одна транзакция на запрос.

    Коммит на выходе, откат на любом исключении. Сервисы делают flush,
    но не commit — иначе частично применённое изменение статуса могло бы
    закрепиться без соответствующей записи в журнале аудита.
    """
    factory = get_session_factory()
    async with factory() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise


async def get_actor(
    x_actor: Annotated[
        str,
        Header(
            alias="X-Actor",
            min_length=3,
            max_length=200,
            description="Идентификатор пользователя, выполняющего действие. "
            "В боевой системе сюда подставляется subject из JWT; "
            "здесь заголовок — осознанная заглушка, но обязательная: "
            "аудит без автора бессмысленен.",
        ),
    ],
) -> str:
    stripped = x_actor.strip()
    if not stripped:
        raise HTTPException(
            status_code=http_status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="X-Actor не может состоять только из пробелов",
        )
    return stripped


def get_cache(request: Request) -> AnalyticsCache:
    return request.app.state.analytics_cache


class Pagination:
    def __init__(
        self,
        settings: Annotated[Settings, Depends(get_settings)],
        limit: Annotated[int | None, Query(ge=1, le=500)] = None,
        offset: Annotated[int, Query(ge=0)] = 0,
    ) -> None:
        self.limit = min(limit or settings.default_page_size, settings.max_page_size)
        self.offset = offset


SessionDep = Annotated[AsyncSession, Depends(get_session)]
ActorDep = Annotated[str, Depends(get_actor)]
CacheDep = Annotated[AnalyticsCache, Depends(get_cache)]
PaginationDep = Annotated[Pagination, Depends(Pagination)]
SettingsDep = Annotated[Settings, Depends(get_settings)]
