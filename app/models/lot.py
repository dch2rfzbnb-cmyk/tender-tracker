from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum
from typing import TYPE_CHECKING

from sqlalchemy import Date, ForeignKey, Integer, Numeric, String, Text, func
from sqlalchemy.dialects.postgresql import ENUM
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:  # pragma: no cover
    from app.models.company import Contractor
    from app.models.tender import Tender


class BidStatus(StrEnum):
    SUBMITTED = "submitted"
    WITHDRAWN = "withdrawn"
    REJECTED = "rejected"
    WINNER = "winner"


bid_status_enum = ENUM(
    BidStatus,
    name="bid_status",
    create_type=False,
    values_callable=lambda enum_cls: [member.value for member in enum_cls],
)


class Lot(Base):
    __tablename__ = "lots"

    id: Mapped[int] = mapped_column(primary_key=True)
    tender_id: Mapped[int] = mapped_column(ForeignKey("tenders.id", ondelete="CASCADE"))
    lot_number: Mapped[int] = mapped_column(Integer)
    title: Mapped[str] = mapped_column(Text)
    okpd2_code: Mapped[str | None] = mapped_column(String(20))
    quantity: Mapped[Decimal] = mapped_column(Numeric(14, 3), default=Decimal("1"))
    start_price: Mapped[Decimal]
    delivery_deadline: Mapped[date | None] = mapped_column(Date)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())

    tender: Mapped[Tender] = relationship(back_populates="lots", lazy="raise")
    bids: Mapped[list[Bid]] = relationship(
        back_populates="lot", lazy="raise", cascade="all, delete-orphan"
    )


class Bid(Base):
    __tablename__ = "bids"

    id: Mapped[int] = mapped_column(primary_key=True)
    lot_id: Mapped[int] = mapped_column(ForeignKey("lots.id", ondelete="CASCADE"))
    contractor_id: Mapped[int] = mapped_column(
        ForeignKey("contractors.id", ondelete="RESTRICT")
    )
    amount: Mapped[Decimal]
    status: Mapped[BidStatus] = mapped_column(
        bid_status_enum, default=BidStatus.SUBMITTED
    )
    comment: Mapped[str | None] = mapped_column(Text)
    submitted_at: Mapped[datetime] = mapped_column(server_default=func.now())

    lot: Mapped[Lot] = relationship(back_populates="bids", lazy="raise")
    contractor: Mapped[Contractor] = relationship(lazy="raise")
