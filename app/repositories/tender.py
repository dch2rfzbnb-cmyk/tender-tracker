"""Доступ к данным тендеров.

Репозиторий отвечает только за «как достать/положить», без бизнес-правил.
Сессию он получает снаружи и никогда не коммитит: управление транзакцией —
задача вызывающего слоя.
"""

from __future__ import annotations

from collections.abc import Sequence

from sqlalchemy import Select, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.domain.status import TenderStatus
from app.models import Company, Contractor, Tender, TenderStatusHistory


class TenderRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    # ------------------------------------------------------------------
    # чтение
    # ------------------------------------------------------------------

    async def get(self, tender_id: int) -> Tender | None:
        stmt = (
            select(Tender)
            .where(Tender.id == tender_id)
            .options(selectinload(Tender.lots), selectinload(Tender.customer))
        )
        return await self.session.scalar(stmt)

    async def get_for_update(self, tender_id: int) -> Tender | None:
        """Читает тендер с блокировкой строки.

        Без FOR UPDATE два одновременных запроса на смену статуса оба
        прочитают 'active', оба сочтут переход допустимым и запишут
        в журнал два конфликтующих события. Блокировка сериализует их,
        и второй запрос честно получит 409.

        with_for_update(of=...) блокирует только строку тендера: лоты
        и заказчик из selectinload под блокировку не попадают.
        """
        stmt = select(Tender).where(Tender.id == tender_id).with_for_update(of=Tender)
        tender = await self.session.scalar(stmt)
        if tender is not None:
            # Догружаем связи уже после взятия блокировки.
            await self.session.refresh(tender, ["lots", "customer"])
        return tender

    def _apply_filters(
        self,
        stmt: Select,
        *,
        status: TenderStatus | None,
        customer_company_id: int | None,
        search: str | None,
    ) -> Select:
        if status is not None:
            stmt = stmt.where(Tender.status == status)
        if customer_company_id is not None:
            stmt = stmt.where(Tender.customer_company_id == customer_company_id)
        if search:
            # Поиск по заголовку обслуживается ix_tenders_title_trgm (GIN trigram),
            # что позволяет ILIKE '%...%' работать через Index Scan.
            stmt = stmt.where(Tender.title.ilike(f"%{search}%"))
        return stmt

    async def list(
        self,
        *,
        status: TenderStatus | None = None,
        customer_company_id: int | None = None,
        search: str | None = None,
        limit: int = 20,
        offset: int = 0,
    ) -> tuple[Sequence[Tender], int]:
        base = select(Tender)
        base = self._apply_filters(
            base,
            status=status,
            customer_company_id=customer_company_id,
            search=search,
        )

        count_stmt = self._apply_filters(
            select(func.count()).select_from(Tender),
            status=status,
            customer_company_id=customer_company_id,
            search=search,
        )
        total = await self.session.scalar(count_stmt) or 0

        stmt = (
            base.options(selectinload(Tender.lots), selectinload(Tender.customer))
            .order_by(Tender.created_at.desc(), Tender.id.desc())
            .limit(limit)
            .offset(offset)
        )
        rows = (await self.session.scalars(stmt)).unique().all()
        return rows, total

    async def history(self, tender_id: int) -> Sequence[TenderStatusHistory]:
        stmt = (
            select(TenderStatusHistory)
            .where(TenderStatusHistory.tender_id == tender_id)
            .order_by(
                TenderStatusHistory.changed_at.desc(), TenderStatusHistory.id.desc()
            )
        )
        return (await self.session.scalars(stmt)).all()

    async def company_exists(self, company_id: int) -> bool:
        stmt = select(func.count()).select_from(Company).where(Company.id == company_id)
        return bool(await self.session.scalar(stmt))

    async def contractor_exists(self, contractor_id: int) -> bool:
        stmt = (
            select(func.count())
            .select_from(Contractor)
            .where(Contractor.id == contractor_id)
        )
        return bool(await self.session.scalar(stmt))

    async def external_id_taken(self, external_id: str) -> bool:
        stmt = (
            select(func.count())
            .select_from(Tender)
            .where(Tender.external_id == external_id)
        )
        return bool(await self.session.scalar(stmt))

    # ------------------------------------------------------------------
    # запись
    # ------------------------------------------------------------------

    def add(self, tender: Tender) -> Tender:
        self.session.add(tender)
        return tender

    def add_history(self, entry: TenderStatusHistory) -> TenderStatusHistory:
        self.session.add(entry)
        return entry

    async def flush(self) -> None:
        await self.session.flush()
