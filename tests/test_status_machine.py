"""Юнит-тесты конечного автомата — без БД и HTTP.

Автомат маленький, поэтому проверяется исчерпывающе: все 16 пар
(откуда, куда) сверяются с явной таблицей ожиданий. Если кто-то добавит
переход, тест упадёт и заставит принять решение осознанно.
"""

from __future__ import annotations

import itertools

import pytest

from app.domain.status import (
    TenderStatus,
    allowed_targets,
    can_transition,
    is_terminal,
)

EXPECTED_ALLOWED: set[tuple[TenderStatus, TenderStatus]] = {
    (TenderStatus.DRAFT, TenderStatus.ACTIVE),
    (TenderStatus.ACTIVE, TenderStatus.WON),
    (TenderStatus.ACTIVE, TenderStatus.LOST),
}


@pytest.mark.parametrize(
    ("source", "target"), list(itertools.product(TenderStatus, TenderStatus))
)
def test_transition_table_is_exhaustive(
    source: TenderStatus, target: TenderStatus
) -> None:
    assert can_transition(source, target) == ((source, target) in EXPECTED_ALLOWED)


def test_terminal_statuses_have_no_exits() -> None:
    for status in (TenderStatus.WON, TenderStatus.LOST):
        assert is_terminal(status)
        assert allowed_targets(status) == frozenset()


def test_draft_and_active_are_not_terminal() -> None:
    assert not is_terminal(TenderStatus.DRAFT)
    assert not is_terminal(TenderStatus.ACTIVE)


def test_no_self_transitions() -> None:
    for status in TenderStatus:
        assert not can_transition(status, status)


def test_russian_labels_cover_all_statuses() -> None:
    labels = {status.label_ru for status in TenderStatus}
    assert labels == {"Черновик", "Активен", "Выигран", "Проигран"}
