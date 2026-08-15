"""Тесты инвариантов, которые держит сама БД.

Смысл этих проверок: даже если сервисный слой обойдут (миграция данных,
скрипт, будущий баг), схема не пропустит некорректное состояние.
"""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError, IntegrityError

pytestmark = pytest.mark.integration


async def test_history_is_append_only(session, customer) -> None:
    """Триггер запрещает править журнал аудита задним числом."""
    from app.models import Tender, TenderStatusHistory

    tender = Tender(
        customer_company_id=customer,
        title="Тендер для проверки журнала",
        start_price=Decimal("1000.00"),
    )
    session.add(tender)
    await session.flush()

    session.add(
        TenderStatusHistory(tender_id=tender.id, to_status="draft", changed_by="seed")
    )
    await session.flush()

    with pytest.raises(DBAPIError, match="append-only"):
        await session.execute(
            text(
                "UPDATE tender_status_history SET changed_by = 'подделка' "
                "WHERE tender_id = :tid"
            ),
            {"tid": tender.id},
        )


async def test_winner_without_won_status_is_rejected(
    session, customer, contractor
) -> None:
    """CHECK ck_tenders_winner: победитель есть ровно тогда, когда статус won."""
    from app.models import Tender

    tender = Tender(
        customer_company_id=customer,
        title="Некорректный тендер",
        start_price=Decimal("1000.00"),
        status="active",
        winner_contractor_id=contractor,
    )
    session.add(tender)
    with pytest.raises(IntegrityError):
        await session.flush()


async def test_terminal_status_requires_closed_at(session, customer, contractor) -> None:
    """CHECK ck_tenders_closed_at: терминальный статус без даты закрытия невозможен."""
    from app.models import Tender

    tender = Tender(
        customer_company_id=customer,
        title="Тендер без даты закрытия",
        start_price=Decimal("1000.00"),
        status="won",
        winner_contractor_id=contractor,
        closed_at=None,
    )
    session.add(tender)
    with pytest.raises(IntegrityError):
        await session.flush()


async def test_single_winner_per_lot(session, customer, contractor) -> None:
    """Частичный уникальный индекс не даёт назначить двух победителей лота."""
    from app.models import Bid, Company, Contractor, Lot, Tender

    tender = Tender(
        customer_company_id=customer,
        title="Тендер с лотом",
        start_price=Decimal("5000.00"),
        status="won",
        winner_contractor_id=contractor,
        closed_at=datetime.now(UTC),
    )
    session.add(tender)
    await session.flush()

    lot = Lot(
        tender_id=tender.id, lot_number=1, title="Лот", start_price=Decimal("5000.00")
    )
    session.add(lot)
    await session.flush()

    other_company = Company(inn="7700000999", name="ООО «Второй участник»")
    session.add(other_company)
    await session.flush()
    other = Contractor(company_id=other_company.id)
    session.add(other)
    await session.flush()

    session.add(
        Bid(
            lot_id=lot.id,
            contractor_id=contractor,
            amount=Decimal("4000.00"),
            status="winner",
        )
    )
    await session.flush()

    session.add(
        Bid(
            lot_id=lot.id,
            contractor_id=other.id,
            amount=Decimal("3900.00"),
            status="winner",
        )
    )
    with pytest.raises(IntegrityError):
        await session.flush()


async def test_invalid_inn_is_rejected(session) -> None:
    from app.models import Company

    session.add(Company(inn="123", name="ООО «Плохой ИНН»"))
    with pytest.raises(IntegrityError):
        await session.flush()
