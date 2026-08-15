"""Бизнес-логика тендеров.

Здесь и только здесь принимаются решения: допустим ли переход статуса,
что записать в журнал, какие поля пересчитать. Роутер занимается HTTP,
репозиторий — SQL, сервис — правилами.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, datetime

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ConflictError, InvalidTransitionError, NotFoundError
from app.domain.status import TenderStatus, allowed_targets, can_transition, is_terminal
from app.models import Lot, Tender, TenderStatusHistory
from app.repositories.tender import TenderRepository
from app.schemas.tender import StatusChangeRequest, TenderCreate, TenderUpdate


def _now() -> datetime:
    return datetime.now(UTC)


class TenderService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.repo = TenderRepository(session)

    # ------------------------------------------------------------------

    async def create(self, payload: TenderCreate, *, actor: str) -> Tender:
        if not await self.repo.company_exists(payload.customer_company_id):
            raise NotFoundError(
                f"Заказчик id={payload.customer_company_id} не найден",
                details={"customer_company_id": payload.customer_company_id},
            )
        if payload.external_id and await self.repo.external_id_taken(payload.external_id):
            raise ConflictError(
                f"Тендер с external_id={payload.external_id} уже заведён",
                details={"external_id": payload.external_id},
            )

        tender = Tender(
            external_id=payload.external_id,
            customer_company_id=payload.customer_company_id,
            title=payload.title,
            description=payload.description,
            status=TenderStatus.DRAFT,
            start_price=payload.start_price,
            currency=payload.currency,
            bids_close_at=payload.bids_close_at,
            lots=[
                Lot(
                    lot_number=lot.lot_number,
                    title=lot.title,
                    okpd2_code=lot.okpd2_code,
                    quantity=lot.quantity,
                    start_price=lot.start_price,
                    delivery_deadline=lot.delivery_deadline,
                )
                for lot in payload.lots
            ],
        )
        self.repo.add(tender)
        await self.repo.flush()

        # Создание — тоже событие жизненного цикла: from_status=NULL.
        # Иначе в истории появится дыра, и «кто завёл тендер» не восстановить.
        self.repo.add_history(
            TenderStatusHistory(
                tender_id=tender.id,
                from_status=None,
                to_status=TenderStatus.DRAFT,
                changed_by=actor,
                reason="Тендер создан",
            )
        )
        await self.repo.flush()
        return await self._reload(tender.id)

    async def get(self, tender_id: int) -> Tender:
        tender = await self.repo.get(tender_id)
        if tender is None:
            raise NotFoundError(f"Тендер id={tender_id} не найден")
        return tender

    async def list(
        self,
        *,
        status: TenderStatus | None,
        customer_company_id: int | None,
        search: str | None,
        limit: int,
        offset: int,
    ) -> tuple[Sequence[Tender], int]:
        return await self.repo.list(
            status=status,
            customer_company_id=customer_company_id,
            search=search,
            limit=limit,
            offset=offset,
        )

    async def update(self, tender_id: int, payload: TenderUpdate) -> Tender:
        tender = await self.repo.get_for_update(tender_id)
        if tender is None:
            raise NotFoundError(f"Тендер id={tender_id} не найден")
        if is_terminal(tender.status):
            raise ConflictError(
                "Карточку завершённого тендера менять нельзя",
                details={"status": tender.status.value},
            )

        for field, value in payload.model_dump(exclude_unset=True).items():
            setattr(tender, field, value)

        await self.repo.flush()
        return await self._reload(tender_id)

    # ------------------------------------------------------------------
    # смена статуса — центральная операция сервиса
    # ------------------------------------------------------------------

    async def change_status(
        self,
        tender_id: int,
        payload: StatusChangeRequest,
        *,
        actor: str,
    ) -> tuple[Tender, TenderStatusHistory]:
        """Меняет статус и пишет запись в журнал в одной транзакции.

        Порядок шагов важен: сначала блокируем строку, потом проверяем
        переход. Проверка до блокировки — классическая гонка TOCTOU.
        """
        tender = await self.repo.get_for_update(tender_id)
        if tender is None:
            raise NotFoundError(f"Тендер id={tender_id} не найден")

        current = tender.status
        target = payload.to_status

        if current is target:
            raise ConflictError(
                f"Тендер уже в статусе «{target.label_ru}»",
                details={"status": target.value},
            )
        if not can_transition(current, target):
            raise InvalidTransitionError(
                f"Переход «{current.label_ru}» → «{target.label_ru}» не разрешён",
                details={
                    "from": current.value,
                    "to": target.value,
                    "allowed": sorted(s.value for s in allowed_targets(current)),
                },
            )

        moment = _now()

        if target is TenderStatus.ACTIVE:
            tender.published_at = tender.published_at or moment
            if tender.bids_close_at and tender.bids_close_at <= tender.published_at:
                raise ConflictError(
                    "Дата окончания приёма заявок должна быть позже публикации",
                    details={"bids_close_at": tender.bids_close_at.isoformat()},
                )

        if target is TenderStatus.WON:
            winner_id = payload.winner_contractor_id
            if winner_id is None:  # pragma: no cover — гарантировано model_validator схемы
                raise ConflictError(
                    "winner_contractor_id обязателен при переходе в 'won'",
                    details={"to_status": "won"},
                )
            if not await self.repo.contractor_exists(winner_id):
                raise NotFoundError(
                    f"Исполнитель id={winner_id} не найден",
                    details={"winner_contractor_id": winner_id},
                )
            tender.winner_contractor_id = winner_id

        if is_terminal(target):
            tender.closed_at = moment

        tender.status = target

        entry = TenderStatusHistory(
            tender_id=tender.id,
            from_status=current,
            to_status=target,
            changed_by=actor,
            reason=payload.reason,
            changed_at=moment,
        )
        self.repo.add_history(entry)
        await self.repo.flush()

        return await self._reload(tender_id), entry

    async def history(self, tender_id: int) -> Sequence[TenderStatusHistory]:
        if await self.repo.get(tender_id) is None:
            raise NotFoundError(f"Тендер id={tender_id} не найден")
        return await self.repo.history(tender_id)

    # ------------------------------------------------------------------

    async def _reload(self, tender_id: int) -> Tender:
        tender = await self.repo.get(tender_id)
        if tender is None:  # pragma: no cover — недостижимо в рамках транзакции
            raise NotFoundError(f"Тендер id={tender_id} не найден")
        return tender
