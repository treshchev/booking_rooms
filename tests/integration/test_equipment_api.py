"""Расширение «Оборудование» по HTTP на поднятом сервисе и настоящей базе."""

import pytest
import pytest_asyncio

# Фикстуры и помощники берём из выданного комплекта
from tests.acceptance.conftest import (  # noqa: F401
    admin,
    alice,
    anon,
    assert_error_shape,
    idem,
    resource,
    slot,
)

pytestmark = pytest.mark.asyncio


@pytest_asyncio.fixture
async def projector(admin):  # noqa: F811
    response = await admin.post("/equipment", json={"name": "Epson", "kind": "projector"})
    assert response.status_code == 201, response.text
    assert response.headers["Location"].endswith(f"/equipment/{response.json()['id']}")
    return response.json()


async def test_only_admin_creates_equipment(alice):  # noqa: F811
    response = await alice.post("/equipment", json={"name": "Epson", "kind": "projector"})
    assert response.status_code == 403
    assert_error_shape(response.json(), "FORBIDDEN")


async def test_unknown_kind_is_rejected(admin):  # noqa: F811
    response = await admin.post("/equipment", json={"name": "Чайник", "kind": "kettle"})
    assert response.status_code == 422
    body = response.json()
    assert_error_shape(body, "VALIDATION_ERROR")
    assert body["error"]["details"][0]["field"] == "kind"
    assert body["error"]["details"][0]["issue"] == "enum"


async def test_filter_rooms_by_equipment(admin, alice, resource, projector):  # noqa: F811
    async def count(kind: str) -> int:
        response = await alice.get("/equipment/resources", params={"kind": kind})
        assert response.status_code == 200, response.text
        return response.json()["pagination"]["total"]

    projectors, whiteboards = await count("projector"), await count("whiteboard")

    attach = f"/equipment/{projector['id']}/attach"
    response = await admin.post(attach, json={"resource_id": resource["id"]})
    assert response.status_code == 200, response.text
    assert response.json()["resource_id"] == resource["id"]

    assert await count("projector") == projectors + 1
    assert await count("whiteboard") == whiteboards

    listed = await alice.get("/equipment", params={"resource_id": resource["id"]})
    assert [item["id"] for item in listed.json()["data"]] == [projector["id"]]


async def test_attached_equipment_is_in_use(admin, resource, projector):  # noqa: F811
    attach = f"/equipment/{projector['id']}/attach"
    body = {"resource_id": resource["id"]}
    assert (await admin.post(attach, json=body)).status_code == 200

    second = await admin.post(attach, json=body)
    assert second.status_code == 409
    assert_error_shape(second.json(), "EQUIPMENT_IN_USE")


async def test_booking_keeps_equipment_in_room(admin, alice, resource, projector):  # noqa: F811
    equipment_url = f"/equipment/{projector['id']}"
    attached = await admin.post(f"{equipment_url}/attach", json={"resource_id": resource["id"]})
    assert attached.status_code == 200
    created = await alice.post("/bookings", json=slot(resource["id"]), headers=idem())
    assert created.status_code == 201, created.text

    refused = await admin.post(f"{equipment_url}/detach")
    assert refused.status_code == 409
    assert_error_shape(refused.json(), "EQUIPMENT_RESERVED")

    await alice.post(f"/bookings/{created.json()['id']}/cancel")
    detached = await admin.post(f"{equipment_url}/detach")
    assert detached.status_code == 200
    assert detached.json()["resource_id"] is None
