from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, ForeignKey, Numeric, SmallInteger, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:  # pragma: no cover
    from app.models.tender import Tender


class Company(Base):
    """Юридическое лицо: и заказчик, и потенциальный участник."""

    __tablename__ = "companies"

    id: Mapped[int] = mapped_column(primary_key=True)
    inn: Mapped[str] = mapped_column(String(12), unique=True)
    kpp: Mapped[str | None] = mapped_column(String(9))
    name: Mapped[str] = mapped_column(Text)
    region_code: Mapped[int | None] = mapped_column(SmallInteger)
    is_customer: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now())

    contractor: Mapped[Contractor | None] = relationship(
        back_populates="company", uselist=False, lazy="selectin"
    )
    tenders: Mapped[list[Tender]] = relationship(back_populates="customer", lazy="raise")


class Contractor(Base):
    """Профиль компании в роли исполнителя (1:1 с Company)."""

    __tablename__ = "contractors"

    id: Mapped[int] = mapped_column(primary_key=True)
    company_id: Mapped[int] = mapped_column(
        ForeignKey("companies.id", ondelete="CASCADE"), unique=True
    )
    rating: Mapped[Decimal | None] = mapped_column(Numeric(3, 2))
    specialization: Mapped[str | None] = mapped_column(Text)
    is_smb: Mapped[bool] = mapped_column(Boolean, default=False)
    in_rnp: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now())

    company: Mapped[Company] = relationship(back_populates="contractor", lazy="selectin")
