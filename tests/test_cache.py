"""Тесты кэша аналитики.

Главное утверждение, которое здесь проверяется: недоступный Redis не ломает
сервис. Это заявлено в SOLUTION.md, значит должно быть подтверждено тестом,
а не обещанием.
"""

from __future__ import annotations

import json

import pytest
from redis.exceptions import ConnectionError as RedisConnectionError

from app.services.cache import AnalyticsCache


class FakeRedis:
    """Минимальная замена Redis: словарь плюс счётчики вызовов."""

    def __init__(self, *, fail_on_get: bool = False, fail_on_set: bool = False) -> None:
        self.store: dict[str, str] = {}
        self.fail_on_get = fail_on_get
        self.fail_on_set = fail_on_set
        self.get_calls = 0
        self.set_calls = 0

    async def get(self, key: str) -> str | None:
        self.get_calls += 1
        if self.fail_on_get:
            raise RedisConnectionError("redis is down")
        return self.store.get(key)

    async def set(self, key: str, value: str, ex: int | None = None) -> None:
        self.set_calls += 1
        if self.fail_on_set:
            raise RedisConnectionError("redis is down")
        self.store[key] = value

    async def ping(self) -> bool:
        return True


async def test_miss_then_hit() -> None:
    redis = FakeRedis()
    cache = AnalyticsCache(redis, ttl=60)
    calls = 0

    async def producer():
        nonlocal calls
        calls += 1
        return [{"value": 1}]

    first, hit = await cache.get_or_set("key", producer)
    assert first == [{"value": 1}]
    assert hit is False
    assert json.loads(redis.store["key"]) == [{"value": 1}]

    second, hit = await cache.get_or_set("key", producer)
    assert second == [{"value": 1}]
    assert hit is True
    # Второй раз запрос в БД не пошёл.
    assert calls == 1


async def test_without_redis_falls_back_to_producer() -> None:
    cache = AnalyticsCache(None, ttl=60)

    async def producer():
        return {"ok": True}

    value, hit = await cache.get_or_set("key", producer)
    assert value == {"ok": True}
    assert hit is False
    assert await cache.ping() is False


@pytest.mark.parametrize("mode", ["fail_on_get", "fail_on_set"])
async def test_broken_redis_does_not_break_request(mode: str) -> None:
    redis = FakeRedis(**{mode: True})
    cache = AnalyticsCache(redis, ttl=60)

    async def producer():
        return {"ok": True}

    value, hit = await cache.get_or_set("key", producer)

    # Данные отданы, ошибка проглочена, поход в кэш был.
    assert value == {"ok": True}
    assert hit is False
    assert redis.get_calls == 1


async def test_corrupted_cache_value_is_ignored() -> None:
    """Мусор в кэше не должен превращаться в 500."""
    redis = FakeRedis()
    redis.store["key"] = "{не json"
    cache = AnalyticsCache(redis, ttl=60)

    async def producer():
        return {"ok": True}

    value, hit = await cache.get_or_set("key", producer)
    assert value == {"ok": True}
    assert hit is False
