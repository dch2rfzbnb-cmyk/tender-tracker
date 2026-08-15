from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Path, Query, Response, status

from app.api.deps import ActorDep, PaginationDep, SessionDep
from app.domain.status import TenderStatus
from app.schemas.common import ErrorResponse, Page
from app.schemas.tender import (
    StatusChangeRequest,
    StatusHistoryRead,
    TenderCreate,
    TenderRead,
    TenderUpdate,
)
from app.services.tender_service import TenderService

router = APIRouter(prefix="/tenders", tags=["tenders"])

TenderId = Annotated[int, Path(ge=1)]

COMMON_ERRORS: dict[int | str, dict[str, Any]] = {
    404: {"model": ErrorResponse, "description": "Ресурс не найден"},
    409: {"model": ErrorResponse, "description": "Недопустимое состояние ресурса"},
}


@router.post(
    "",
    response_model=TenderRead,
    status_code=status.HTTP_201_CREATED,
    summary="Создать тендер",
    responses=COMMON_ERRORS,
)
async def create_tender(
    payload: TenderCreate,
    session: SessionDep,
    actor: ActorDep,
    response: Response,
) -> TenderRead:
    tender = await TenderService(session).create(payload, actor=actor)
    response.headers["Location"] = f"/api/v1/tenders/{tender.id}"
    return TenderRead.model_validate(tender)


@router.get(
    "",
    response_model=Page[TenderRead],
    summary="Список тендеров с фильтрами и пагинацией",
)
async def list_tenders(
    session: SessionDep,
    pagination: PaginationDep,
    tender_status: Annotated[
        TenderStatus | None, Query(alias="status", description="Фильтр по статусу")
    ] = None,
    customer_company_id: Annotated[int | None, Query(ge=1)] = None,
    search: Annotated[str | None, Query(min_length=2, max_length=200)] = None,
) -> Page[TenderRead]:
    items, total = await TenderService(session).list(
        status=tender_status,
        customer_company_id=customer_company_id,
        search=search,
        limit=pagination.limit,
        offset=pagination.offset,
    )
    return Page[TenderRead](
        items=[TenderRead.model_validate(item) for item in items],
        total=total,
        limit=pagination.limit,
        offset=pagination.offset,
    )


@router.get(
    "/{tender_id}",
    response_model=TenderRead,
    summary="Карточка тендера",
    responses=COMMON_ERRORS,
)
async def get_tender(tender_id: TenderId, session: SessionDep) -> TenderRead:
    return TenderRead.model_validate(await TenderService(session).get(tender_id))


@router.patch(
    "/{tender_id}",
    response_model=TenderRead,
    summary="Изменить карточку тендера (кроме статуса)",
    responses=COMMON_ERRORS,
)
async def update_tender(
    tender_id: TenderId,
    payload: TenderUpdate,
    session: SessionDep,
) -> TenderRead:
    tender = await TenderService(session).update(tender_id, payload)
    return TenderRead.model_validate(tender)


@router.post(
    "/{tender_id}/status",
    response_model=StatusHistoryRead,
    status_code=status.HTTP_200_OK,
    summary="Сменить статус тендера",
    description=(
        "Проверяет допустимость перехода по конечному автомату "
        "(draft → active → won|lost) и атомарно записывает событие "
        "в журнал истории. Возвращает созданную запись журнала."
    ),
    responses=COMMON_ERRORS,
)
async def change_status(
    tender_id: TenderId,
    payload: StatusChangeRequest,
    session: SessionDep,
    actor: ActorDep,
) -> StatusHistoryRead:
    _, entry = await TenderService(session).change_status(tender_id, payload, actor=actor)
    return StatusHistoryRead.model_validate(entry)


@router.get(
    "/{tender_id}/history",
    response_model=list[StatusHistoryRead],
    summary="История изменений статуса",
    responses=COMMON_ERRORS,
)
async def get_history(
    tender_id: TenderId, session: SessionDep
) -> list[StatusHistoryRead]:
    entries = await TenderService(session).history(tender_id)
    return [StatusHistoryRead.model_validate(entry) for entry in entries]
