"""Правила расширения «Оборудование» без базы и HTTP."""

from datetime import timedelta

import pytest

from src.errors import ConflictError, NotFoundError
from src.models import Booking, Equipment, Resource, utc_now
from src.services.equipment import EquipmentService
from tests.unit.fakes import (
    FakeBookingRepository,
    FakeEquipmentRepository,
    FakeResourceRepository,
    FakeSession,
)

pytestmark = pytest.mark.asyncio

ACTIVE_ROOM = 1
OTHER_ROOM = 2
INACTIVE_ROOM = 3
PROJECTOR = 1


def make_service(*bookings: Booking) -> EquipmentService:
    return EquipmentService(
        session=FakeSession(),
        equipment=FakeEquipmentRepository(Equipment(name="Epson", kind="projector")),
        resources=FakeResourceRepository(
            Resource(name="Эверест", capacity=6, is_active=True),
            Resource(name="Эльбрус", capacity=4, is_active=True),
            Resource(name="Архив", capacity=2, is_active=False),
        ),
        bookings=FakeBookingRepository(*bookings),
    )


def booking(status: str, ends_in: timedelta) -> Booking:
    ends_at = utc_now() + ends_in
    return Booking(
        resource_id=ACTIVE_ROOM,
        user_id=1,
        starts_at=ends_at - timedelta(hours=1),
        ends_at=ends_at,
        status=status,
    )


async def test_attach_puts_equipment_into_room():
    equipment = await make_service().attach(PROJECTOR, ACTIVE_ROOM)
    assert equipment.resource_id == ACTIVE_ROOM


async def test_attached_equipment_cannot_be_attached_again():
    service = make_service()
    await service.attach(PROJECTOR, ACTIVE_ROOM)
    with pytest.raises(ConflictError) as error:
        await service.attach(PROJECTOR, OTHER_ROOM)
    assert error.value.code == "EQUIPMENT_IN_USE"
    assert (await service.get(PROJECTOR)).resource_id == ACTIVE_ROOM


async def test_attach_to_inactive_room_is_conflict():
    with pytest.raises(ConflictError) as error:
        await make_service().attach(PROJECTOR, INACTIVE_ROOM)
    assert error.value.code == "RESOURCE_INACTIVE"


@pytest.mark.parametrize("status", ["pending", "confirmed"])
async def test_detach_from_booked_room_is_conflict(status):
    service = make_service(booking(status, ends_in=timedelta(days=1)))
    await service.attach(PROJECTOR, ACTIVE_ROOM)
    with pytest.raises(ConflictError) as error:
        await service.detach(PROJECTOR)
    assert error.value.code == "EQUIPMENT_RESERVED"
    assert (await service.get(PROJECTOR)).resource_id == ACTIVE_ROOM


async def test_cancelled_and_finished_bookings_do_not_prevent_detach():
    service = make_service(
        booking("cancelled", ends_in=timedelta(days=1)),
        booking("confirmed", ends_in=timedelta(days=-1)),
    )
    await service.attach(PROJECTOR, ACTIVE_ROOM)
    equipment = await service.detach(PROJECTOR)
    assert equipment.resource_id is None


async def test_detach_from_nowhere_is_conflict():
    with pytest.raises(ConflictError) as error:
        await make_service().detach(PROJECTOR)
    assert error.value.code == "INVALID_STATE"


async def test_unknown_equipment_is_not_found():
    with pytest.raises(NotFoundError):
        await make_service().attach(999, ACTIVE_ROOM)
