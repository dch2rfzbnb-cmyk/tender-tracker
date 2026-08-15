"""Тесты аналитики.

Проверяют не только ручки API, но и то, что файлы sql/queries/*.sql
исполняются на актуальной схеме: эти файлы — деливерабл задания 4,
и они не должны тихо протухнуть вместе с изменением схемы.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest
from sqlalchemy import text

from app.repositories.analytics import load_query

pytestmark = pytest.mark.integration


@pytest.fixture
async def won_tender(session, customer, contractor):
    """Выигранный тендер с одним лотом и победившей ставкой."""
    from app.models import Bid, Lot, Tender, TenderStatusHistory

    now = datetime.now(UTC)
    tender = Tender(
        customer_company_id=customer,
        title="Выигранный тендер",
        start_price=Decimal("1000000.00"),
        status="won",
        winner_contractor_id=contractor,
        published_at=now - timedelta(days=30),
        closed_at=now - timedelta(days=1),
    )
    session.add(tender)
    await session.flush()

    lot = Lot(
        tender_id=tender.id,
        lot_number=1,
        title="Лот 1",
        start_price=Decimal("1000000.00"),
    )
    session.add(lot)
    await session.flush()

    session.add(
        Bid(
            lot_id=lot.id,
            contractor_id=contractor,
            amount=Decimal("800000.00"),
            status="winner",
        )
    )
    session.add_all(
        [
            TenderStatusHistory(
                tender_id=tender.id,
                to_status="draft",
                changed_by="seed",
                changed_at=now - timedelta(days=31),
            ),
            TenderStatusHistory(
                tender_id=tender.id,
                from_status="draft",
                to_status="active",
                changed_by="seed",
                changed_at=now - timedelta(days=30),
            ),
            TenderStatusHistory(
                tender_id=tender.id,
                from_status="active",
                to_status="won",
                changed_by="seed",
                changed_at=now - timedelta(days=1),
            ),
        ]
    )
    await session.flush()
    return tender


# ---------------------------------------------------------------------
# сырые SQL-файлы
# ---------------------------------------------------------------------


async def test_top_contractors_sql_runs_and_ranks(session, won_tender) -> None:
    now = datetime.now(UTC)
    rows = (
        (
            await session.execute(
                text(load_query("top_contractors")),
                {
                    "period_start": now - timedelta(days=7),
                    "period_end": now + timedelta(days=1),
                    "top_n": 3,
                },
            )
        )
        .mappings()
        .all()
    )

    assert len(rows) == 1
    row = rows[0]
    assert row["name"] == "ООО «Тестовый исполнитель»"
    assert row["won_tenders"] == 1
    assert row["total_contract_amount"] == Decimal("800000.00")
    # Экономия: 1 - 800000/1000000 = 20 %
    assert row["avg_discount_pct"] == Decimal("20.00")
    assert row["rnk"] == 1


async def test_top_contractors_respects_period(session, won_tender) -> None:
    """Тендер, закрытый вне окна, в отчёт не попадает."""
    now = datetime.now(UTC)
    rows = (
        (
            await session.execute(
                text(load_query("top_contractors")),
                {
                    "period_start": now - timedelta(days=400),
                    "period_end": now - timedelta(days=300),
                    "top_n": 3,
                },
            )
        )
        .mappings()
        .all()
    )
    assert rows == []


async def test_customer_efficiency_sql_runs(session, won_tender) -> None:
    rows = (
        (
            await session.execute(
                text(load_query("customer_efficiency")),
                {"since": datetime.now(UTC) - timedelta(days=365)},
            )
        )
        .mappings()
        .all()
    )

    assert len(rows) == 1
    row = rows[0]
    assert row["tenders_total"] == 1
    assert row["tenders_won"] == 1
    assert row["success_rate_pct"] == Decimal("100.0")
    # Цикл active -> won длился 29 дней
    assert row["median_cycle_days"] == Decimal("29.0")
    assert row["avg_price_drop_pct"] == Decimal("20.00")
    assert row["rank_by_volume"] == 1


# ---------------------------------------------------------------------
# HTTP-слой
# ---------------------------------------------------------------------


async def test_top_contractors_endpoint(client, won_tender) -> None:
    now = datetime.now(UTC)
    response = await client.get(
        "/api/v1/analytics/top-contractors",
        params={
            "period_start": (now - timedelta(days=7)).isoformat(),
            "period_end": (now + timedelta(days=1)).isoformat(),
            "top_n": 3,
        },
    )
    assert response.status_code == 200
    assert response.headers["X-Cache"] == "MISS"  # кэш отключён в тестах

    body = response.json()
    assert len(body) == 1
    assert body[0]["total_contract_amount"] == 800000.0


async def test_customer_efficiency_endpoint(client, won_tender) -> None:
    response = await client.get(
        "/api/v1/analytics/customer-efficiency", params={"months": 12}
    )
    assert response.status_code == 200
    body = response.json()
    assert body[0]["tenders_won"] == 1


async def test_health_endpoints(client) -> None:
    assert (await client.get("/health/live")).status_code == 200

    ready = await client.get("/health/ready")
    assert ready.status_code == 200
    payload = ready.json()
    assert payload["checks"]["database"] is True
    # Redis в тестах не поднят — сервис остаётся готовым.
    assert payload["checks"]["cache"] is False
