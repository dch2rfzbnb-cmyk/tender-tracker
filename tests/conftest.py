"""Общие фикстуры тестов.

Тесты идут против настоящего PostgreSQL, а не SQLite. Половина ценности
схемы — ENUM-типы, частичные индексы, CHECK-и и триггер неизменяемости
журнала; на SQLite всё это молча исчезло бы, и тесты проверяли бы
несуществующую систему.

Изоляция: каждый тест выполняется внутри внешней транзакции, которая
откатывается после теста. Сессия приложения присоединяется к ней через
SAVEPOINT (join_transaction_mode="create_savepoint"), поэтому даже
commit() внутри кода не пробивает изоляцию.
"""

from __future__ import annotations

import os
from collections.abc import AsyncIterator
from decimal import Decimal
from pathlib import Path

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.pool import NullPool

ROOT = Path(__file__).resolve().parents[1]
SCHEMA_SQL = (ROOT / "sql" / "01_schema.sql").read_text(encoding="utf-8")

TEST_DATABASE_URL = os.getenv(
    "TEST_DATABASE_URL",
    "postgresql+asyncpg://tender:tender@127.0.0.1:5432/tender_test",
)


@pytest.fixture(scope="session")
def prepared_schema() -> None:
    """Один раз за прогон пересоздаёт схему в тестовой БД.

    Фикстура синхронная и работает через psycopg намеренно: асинхронная
    фикстура сессионного скоупа жила бы в отдельном event loop от тестов
    и приводила бы к зависаниям. Плюс psycopg, в отличие от asyncpg,
    спокойно выполняет многокомандный DDL-скрипт целиком.
    """
    import psycopg

    dsn = TEST_DATABASE_URL.replace("postgresql+asyncpg://", "postgresql://")
    with psycopg.connect(dsn, autocommit=True) as conn:
        conn.execute("DROP SCHEMA IF EXISTS public CASCADE")
        conn.execute("CREATE SCHEMA public")
        conn.execute(SCHEMA_SQL)


@pytest_asyncio.fixture
async def engine(prepared_schema):
    engine = create_async_engine(TEST_DATABASE_URL, poolclass=NullPool)
    yield engine
    await engine.dispose()


@pytest_asyncio.fixture
async def session(engine) -> AsyncIterator[AsyncSession]:
    connection = await engine.connect()
    transaction = await connection.begin()
    async_session = AsyncSession(
        bind=connection,
        expire_on_commit=False,
        join_transaction_mode="create_savepoint",
    )
    try:
        yield async_session
    finally:
        await async_session.close()
        await transaction.rollback()
        await connection.close()


@pytest_asyncio.fixture
async def app(session):
    """Приложение с подменённой сессией и без внешних зависимостей.

    lifespan не запускается специально: поднимать Redis ради юнит-тестов
    не нужно, а кэш умеет работать в режиме «его нет».
    """
    from app.api.deps import get_session
    from app.main import create_app
    from app.services.cache import AnalyticsCache

    application = create_app()
    application.state.analytics_cache = AnalyticsCache(None, ttl=0)

    async def override_session() -> AsyncIterator[AsyncSession]:
        yield session

    application.dependency_overrides[get_session] = override_session
    return application


@pytest_asyncio.fixture
async def client(app) -> AsyncIterator[AsyncClient]:
    transport = ASGITransport(app=app)
    async with AsyncClient(
        transport=transport,
        base_url="http://test",
        headers={"X-Actor": "tester@example.com"},
    ) as ac:
        yield ac


@pytest_asyncio.fixture
async def customer(session) -> int:
    """Компания-заказчик."""
    from app.models import Company

    company = Company(inn="7712345678", name="ГБУ «Тестовый заказчик»", is_customer=True)
    session.add(company)
    await session.flush()
    return company.id


@pytest_asyncio.fixture
async def contractor(session) -> int:
    """Компания-исполнитель вместе с профилем поставщика."""
    from app.models import Company, Contractor

    company = Company(inn="7798765432", name="ООО «Тестовый исполнитель»")
    session.add(company)
    await session.flush()
    profile = Contractor(company_id=company.id, rating=Decimal("4.50"))
    session.add(profile)
    await session.flush()
    return profile.id


@pytest.fixture
def tender_payload(customer: int) -> dict:
    return {
        "customer_company_id": customer,
        "title": "Капитальный ремонт кровли",
        "start_price": "1500000.00",
        "lots": [
            {"lot_number": 1, "title": "Кровельные работы", "start_price": "1500000.00"}
        ],
    }
