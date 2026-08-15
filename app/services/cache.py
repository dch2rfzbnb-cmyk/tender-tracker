"""Кэш аналитики поверх Redis.

Аналитические запросы бегут по всей истории закупок и стоят дорого,
при этом дашборд опрашивает их куда чаще, чем меняются данные.
Кэш здесь — не украшение архитектуры, а способ не класть БД
периодическими обновлениями страницы.

Важное свойство: недоступность Redis не должна ронять API. При ошибке
подключения сервис просто считает запрос напрямую и логирует предупреждение —
кэш деградирует, функциональность нет.
"""

from __future__ import annotations

import json
import logging
from collections.abc import Awaitable, Callable
from typing import Any

from redis.asyncio import Redis
from redis.exceptions import RedisError

logger = logging.getLogger(__name__)


class AnalyticsCache:
    def __init__(self, redis: Redis | None, ttl: int) -> None:
        self._redis = redis
        self._ttl = ttl

    async def get_or_set(
        self,
        key: str,
        producer: Callable[[], Awaitable[Any]],
    ) -> tuple[Any, bool]:
        """Возвращает (значение, признак попадания в кэш)."""
        if self._redis is None:
            return await producer(), False

        try:
            cached = await self._redis.get(key)
            if cached is not None:
                return json.loads(cached), True
        except (RedisError, OSError, ValueError) as exc:
            logger.warning("Кэш недоступен на чтении (%s): %s", key, exc)

        value = await producer()

        try:
            await self._redis.set(key, json.dumps(value, default=str), ex=self._ttl)
        except (RedisError, OSError) as exc:
            logger.warning("Кэш недоступен на записи (%s): %s", key, exc)

        return value, False

    async def ping(self) -> bool:
        if self._redis is None:
            return False
        try:
            return bool(await self._redis.ping())
        except (RedisError, OSError):
            return False
