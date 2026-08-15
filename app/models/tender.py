from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import CHAR, ForeignKey, Text, func
from sqlalchemy.dialects.postgresql import ENUM
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.domain.status import TenderStatus

if TYPE_CHECKING:  # pragma: no cover
    from app.models.company import Company, Contractor
    from app.models.lot import Lot

# Тип уже создан миграцией 0001 (sql/01_schema.sql), поэтому create_type=False:
# SQLAlchemy не должен пытаться выпустить CREATE TYPE повторно.
tender_status_enum = ENUM(
    TenderStatus,
    name="tender_status",
    create_type=False,
    values_callable=lambda enum_cls: [member.value for member in enum_cls],
)


class Tender(Base):
    __tablename__ = "tenders"

    id: Mapped[int] = mapped_column(primary_key=True)
    external_id: Mapped[str | None] = mapped_column(Text, unique=True)
    customer_company_id: Mapped[int] = mapped_column(
        ForeignKey("companies.id", ondelete="RESTRICT")
    )
    title: Mapped[str] = mapped_column(Text)
    description: Mapped[str | None] = mapped_column(Text)
    status: Mapped[TenderStatus] = mapped_column(
        tender_status_enum, default=TenderStatus.DRAFT
    )
    start_price: Mapped[Decimal]
    currency: Mapped[str] = mapped_column(CHAR(3), default="RUB")
    published_at: Mapped[datetime | None]
    bids_close_at: Mapped[datetime | None]
    closed_at: Mapped[datetime | None]
    winner_contractor_id: Mapped[int | None] = mapped_column(
        ForeignKey("contractors.id", ondelete="RESTRICT")
    )
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now())

    customer: Mapped[Company] = relationship(
        back_populates="tenders", lazy="selectin", foreign_keys=[customer_company_id]
    )
    winner: Mapped[Contractor | None] = relationship(
        lazy="selectin", foreign_keys=[winner_contractor_id]
    )
    lots: Mapped[list[Lot]] = relationship(
        back_populates="tender",
        lazy="selectin",
        cascade="all, delete-orphan",
        order_by="Lot.lot_number",
    )
    history: Mapped[list[TenderStatusHistory]] = relationship(
        back_populates="tender",
        lazy="raise",  # история грузится только явным запросом: она растёт
        cascade="all, delete-orphan",
        order_by="TenderStatusHistory.changed_at.desc()",
    )


class TenderStatusHistory(Base):
    """Журнал изменений статуса: кто, когда, почему.

    Только на дозапись — UPDATE запрещён триггером в БД.
    """

    __tablename__ = "tender_status_history"

    id: Mapped[int] = mapped_column(primary_key=True)
    tender_id: Mapped[int] = mapped_column(ForeignKey("tenders.id", ondelete="CASCADE"))
    from_status: Mapped[TenderStatus | None] = mapped_column(tender_status_enum)
    to_status: Mapped[TenderStatus] = mapped_column(tender_status_enum)
    changed_by: Mapped[str] = mapped_column(Text)
    reason: Mapped[str | None] = mapped_column(Text)
    changed_at: Mapped[datetime] = mapped_column(server_default=func.now())

    tender: Mapped[Tender] = relationship(back_populates="history", lazy="raise")
