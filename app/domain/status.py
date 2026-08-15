"""Конечный автомат статусов тендера.

Вынесен в отдельный модуль намеренно: это единственное место, где описано,
какие переходы вообще существуют. Ни роутер, ни репозиторий не имеют права
рассуждать о статусах — иначе через полгода правил станет три комплекта
и они разойдутся.

    draft ──► active ──┬──► won   (терминальный)
                       └──► lost  (терминальный)

Обратных переходов нет сознательно: тендер, ушедший в торги, нельзя
«вернуть в черновик» — на него уже поданы заявки, и откат исказил бы
историю. Отмену процедуры в реальной системе моделировали бы отдельным
статусом cancelled; здесь набор статусов зафиксирован техзаданием.
"""

from __future__ import annotations

from enum import StrEnum
from types import MappingProxyType


class TenderStatus(StrEnum):
    DRAFT = "draft"
    ACTIVE = "active"
    WON = "won"
    LOST = "lost"

    @property
    def label_ru(self) -> str:
        return _LABELS[self]


_LABELS: dict[TenderStatus, str] = {
    TenderStatus.DRAFT: "Черновик",
    TenderStatus.ACTIVE: "Активен",
    TenderStatus.WON: "Выигран",
    TenderStatus.LOST: "Проигран",
}

#: Разрешённые переходы. MappingProxyType — чтобы таблицу нельзя было
#: «пропатчить» в рантайме из другого модуля.
ALLOWED_TRANSITIONS: MappingProxyType[TenderStatus, frozenset[TenderStatus]] = (
    MappingProxyType(
        {
            TenderStatus.DRAFT: frozenset({TenderStatus.ACTIVE}),
            TenderStatus.ACTIVE: frozenset({TenderStatus.WON, TenderStatus.LOST}),
            TenderStatus.WON: frozenset(),
            TenderStatus.LOST: frozenset(),
        }
    )
)

TERMINAL_STATUSES: frozenset[TenderStatus] = frozenset(
    {TenderStatus.WON, TenderStatus.LOST}
)


def can_transition(current: TenderStatus, target: TenderStatus) -> bool:
    return target in ALLOWED_TRANSITIONS[current]


def allowed_targets(current: TenderStatus) -> frozenset[TenderStatus]:
    return ALLOWED_TRANSITIONS[current]


def is_terminal(status: TenderStatus) -> bool:
    return status in TERMINAL_STATUSES
