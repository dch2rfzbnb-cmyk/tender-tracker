"""Интеграционные тесты API тендеров."""

from __future__ import annotations

import pytest
from httpx import AsyncClient

pytestmark = pytest.mark.integration


async def create_tender(client: AsyncClient, payload: dict) -> dict:
    response = await client.post("/api/v1/tenders", json=payload)
    assert response.status_code == 201, response.text
    return response.json()


# ---------------------------------------------------------------------
# создание и чтение
# ---------------------------------------------------------------------


async def test_create_returns_draft_with_lots(client, tender_payload) -> None:
    body = await create_tender(client, tender_payload)

    assert body["status"] == "draft"
    assert body["status_label"] == "Черновик"
    assert body["closed_at"] is None
    assert body["winner_contractor_id"] is None
    assert len(body["lots"]) == 1
    assert body["customer"]["inn"] == "7712345678"


async def test_creation_is_recorded_in_history(client, tender_payload) -> None:
    """Создание тендера — тоже событие: from_status=None."""
    tender = await create_tender(client, tender_payload)

    response = await client.get(f"/api/v1/tenders/{tender['id']}/history")
    assert response.status_code == 200
    entries = response.json()

    assert len(entries) == 1
    assert entries[0]["from_status"] is None
    assert entries[0]["to_status"] == "draft"
    assert entries[0]["changed_by"] == "tester@example.com"


async def test_unknown_customer_gives_404(client, tender_payload) -> None:
    tender_payload["customer_company_id"] = 10**9
    response = await client.post("/api/v1/tenders", json=tender_payload)
    assert response.status_code == 404
    assert response.json()["code"] == "not_found"


async def test_duplicate_external_id_gives_409(client, tender_payload) -> None:
    tender_payload["external_id"] = "0173200001000042"
    await create_tender(client, tender_payload)

    response = await client.post("/api/v1/tenders", json=tender_payload)
    assert response.status_code == 409
    assert response.json()["code"] == "conflict"


async def test_duplicate_lot_numbers_rejected(client, tender_payload) -> None:
    tender_payload["lots"] = [
        {"lot_number": 1, "title": "A", "start_price": "1000.00"},
        {"lot_number": 1, "title": "B", "start_price": "1000.00"},
    ]
    response = await client.post("/api/v1/tenders", json=tender_payload)
    assert response.status_code == 422


async def test_actor_header_is_required(client, tender_payload) -> None:
    """Аудит без автора не имеет смысла, поэтому заголовок обязателен."""
    response = await client.post(
        "/api/v1/tenders", json=tender_payload, headers={"X-Actor": ""}
    )
    assert response.status_code == 422


async def test_get_missing_tender_gives_404(client) -> None:
    response = await client.get("/api/v1/tenders/999999")
    assert response.status_code == 404


# ---------------------------------------------------------------------
# список и фильтры
# ---------------------------------------------------------------------


async def test_list_filters_by_status_and_paginates(client, tender_payload) -> None:
    for index in range(3):
        payload = dict(tender_payload, title=f"Тендер {index}")
        await create_tender(client, payload)

    response = await client.get("/api/v1/tenders", params={"status": "draft", "limit": 2})
    assert response.status_code == 200
    page = response.json()

    assert page["total"] == 3
    assert len(page["items"]) == 2
    assert page["limit"] == 2

    empty = await client.get("/api/v1/tenders", params={"status": "won"})
    assert empty.json()["total"] == 0


async def test_list_search_by_title(client, tender_payload) -> None:
    await create_tender(client, dict(tender_payload, title="Поставка томографа"))
    await create_tender(client, dict(tender_payload, title="Уборка помещений"))

    response = await client.get("/api/v1/tenders", params={"search": "томограф"})
    assert response.json()["total"] == 1


# ---------------------------------------------------------------------
# смена статуса
# ---------------------------------------------------------------------


async def test_full_happy_path_draft_active_won(
    client, tender_payload, contractor
) -> None:
    tender = await create_tender(client, tender_payload)
    tender_id = tender["id"]

    activate = await client.post(
        f"/api/v1/tenders/{tender_id}/status",
        json={"to_status": "active", "reason": "Извещение опубликовано"},
    )
    assert activate.status_code == 200
    assert activate.json()["from_status"] == "draft"

    current = (await client.get(f"/api/v1/tenders/{tender_id}")).json()
    assert current["status"] == "active"
    assert current["published_at"] is not None

    win = await client.post(
        f"/api/v1/tenders/{tender_id}/status",
        json={
            "to_status": "won",
            "reason": "Определён победитель",
            "winner_contractor_id": contractor,
        },
    )
    assert win.status_code == 200

    final = (await client.get(f"/api/v1/tenders/{tender_id}")).json()
    assert final["status"] == "won"
    assert final["closed_at"] is not None
    assert final["winner_contractor_id"] == contractor

    history = (await client.get(f"/api/v1/tenders/{tender_id}/history")).json()
    assert [entry["to_status"] for entry in history] == ["won", "active", "draft"]
    assert history[0]["reason"] == "Определён победитель"


@pytest.mark.parametrize("target", ["won", "lost"])
async def test_draft_cannot_jump_to_terminal(
    client, tender_payload, contractor, target
) -> None:
    tender = await create_tender(client, tender_payload)
    payload = {"to_status": target}
    if target == "won":
        payload["winner_contractor_id"] = contractor

    response = await client.post(f"/api/v1/tenders/{tender['id']}/status", json=payload)
    assert response.status_code == 409
    body = response.json()
    assert body["code"] == "invalid_status_transition"
    assert body["details"]["allowed"] == ["active"]


async def test_terminal_status_is_final(client, tender_payload, contractor) -> None:
    tender = await create_tender(client, tender_payload)
    await client.post(
        f"/api/v1/tenders/{tender['id']}/status", json={"to_status": "active"}
    )
    await client.post(
        f"/api/v1/tenders/{tender['id']}/status",
        json={"to_status": "lost", "reason": "Проиграли"},
    )

    response = await client.post(
        f"/api/v1/tenders/{tender['id']}/status",
        json={"to_status": "won", "winner_contractor_id": contractor},
    )
    assert response.status_code == 409
    assert response.json()["details"]["allowed"] == []


async def test_repeated_status_is_conflict(client, tender_payload) -> None:
    tender = await create_tender(client, tender_payload)
    response = await client.post(
        f"/api/v1/tenders/{tender['id']}/status", json={"to_status": "draft"}
    )
    assert response.status_code == 409


async def test_won_requires_winner(client, tender_payload) -> None:
    tender = await create_tender(client, tender_payload)
    await client.post(
        f"/api/v1/tenders/{tender['id']}/status", json={"to_status": "active"}
    )

    response = await client.post(
        f"/api/v1/tenders/{tender['id']}/status", json={"to_status": "won"}
    )
    assert response.status_code == 422


async def test_winner_forbidden_for_lost(client, tender_payload, contractor) -> None:
    tender = await create_tender(client, tender_payload)
    await client.post(
        f"/api/v1/tenders/{tender['id']}/status", json={"to_status": "active"}
    )

    response = await client.post(
        f"/api/v1/tenders/{tender['id']}/status",
        json={"to_status": "lost", "winner_contractor_id": contractor},
    )
    assert response.status_code == 422


async def test_unknown_winner_gives_404(client, tender_payload) -> None:
    tender = await create_tender(client, tender_payload)
    await client.post(
        f"/api/v1/tenders/{tender['id']}/status", json={"to_status": "active"}
    )

    response = await client.post(
        f"/api/v1/tenders/{tender['id']}/status",
        json={"to_status": "won", "winner_contractor_id": 10**9},
    )
    assert response.status_code == 404


# ---------------------------------------------------------------------
# редактирование карточки
# ---------------------------------------------------------------------


async def test_patch_updates_only_given_fields(client, tender_payload) -> None:
    tender = await create_tender(client, tender_payload)

    response = await client.patch(
        f"/api/v1/tenders/{tender['id']}", json={"title": "Новое название"}
    )
    assert response.status_code == 200
    body = response.json()

    assert body["title"] == "Новое название"
    assert body["start_price"] == tender["start_price"]


async def test_closed_tender_cannot_be_edited(client, tender_payload) -> None:
    tender = await create_tender(client, tender_payload)
    await client.post(
        f"/api/v1/tenders/{tender['id']}/status", json={"to_status": "active"}
    )
    await client.post(
        f"/api/v1/tenders/{tender['id']}/status", json={"to_status": "lost"}
    )

    response = await client.patch(
        f"/api/v1/tenders/{tender['id']}", json={"title": "Поздняя правка"}
    )
    assert response.status_code == 409
