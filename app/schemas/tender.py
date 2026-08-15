from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.domain.status import TenderStatus

MONEY = Field(gt=0, max_digits=18, decimal_places=2)


class LotCreate(BaseModel):
    lot_number: int = Field(ge=1)
    title: str = Field(min_length=1, max_length=500)
    okpd2_code: str | None = Field(default=None, max_length=20)
    quantity: Decimal = Field(default=Decimal("1"), gt=0)
    start_price: Decimal = MONEY
    delivery_deadline: date | None = None


class LotRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    lot_number: int
    title: str
    okpd2_code: str | None
    quantity: Decimal
    start_price: Decimal
    delivery_deadline: date | None


class TenderCreate(BaseModel):
    external_id: str | None = Field(default=None, max_length=64)
    customer_company_id: int
    title: str = Field(min_length=1, max_length=500)
    description: str | None = None
    start_price: Decimal = MONEY
    currency: str = Field(default="RUB", pattern="^[A-Z]{3}$")
    bids_close_at: datetime | None = None
    lots: list[LotCreate] = Field(default_factory=list)

    @field_validator("title", "external_id")
    @classmethod
    def strip(cls, value: str | None) -> str | None:
        return value.strip() if value else value

    @model_validator(mode="after")
    def check_lot_numbers(self) -> TenderCreate:
        numbers = [lot.lot_number for lot in self.lots]
        if len(numbers) != len(set(numbers)):
            raise ValueError("номера лотов внутри тендера должны быть уникальны")
        return self


class TenderUpdate(BaseModel):
    """Частичное обновление карточки. Статус здесь менять нельзя —
    для этого есть отдельная ручка со своей валидацией и аудитом."""

    title: str | None = Field(default=None, min_length=1, max_length=500)
    description: str | None = None
    start_price: Decimal | None = Field(default=None, gt=0)
    bids_close_at: datetime | None = None


class StatusChangeRequest(BaseModel):
    to_status: TenderStatus
    reason: str | None = Field(default=None, max_length=1000)
    winner_contractor_id: int | None = Field(
        default=None,
        description="Обязателен при переходе в 'won' и запрещён в остальных случаях",
    )

    @model_validator(mode="after")
    def check_winner(self) -> StatusChangeRequest:
        if self.to_status is TenderStatus.WON and self.winner_contractor_id is None:
            raise ValueError("для перехода в 'won' нужно указать winner_contractor_id")
        if self.to_status is not TenderStatus.WON and self.winner_contractor_id:
            raise ValueError("winner_contractor_id допустим только при переходе в 'won'")
        return self


class StatusHistoryRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    from_status: TenderStatus | None
    to_status: TenderStatus
    changed_by: str
    reason: str | None
    changed_at: datetime


class CustomerRef(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    inn: str
    name: str


class TenderRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    external_id: str | None
    title: str
    description: str | None
    status: TenderStatus
    status_label: str = ""
    start_price: Decimal
    currency: str
    published_at: datetime | None
    bids_close_at: datetime | None
    closed_at: datetime | None
    winner_contractor_id: int | None
    customer: CustomerRef
    lots: list[LotRead]
    created_at: datetime
    updated_at: datetime

    @model_validator(mode="after")
    def fill_label(self) -> TenderRead:
        if not self.status_label:
            self.status_label = self.status.label_ru
        return self
