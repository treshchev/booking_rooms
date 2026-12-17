"""Правила бронирования без базы и HTTP."""

from datetime import UTC, date, datetime, timedelta
from uuid import uuid4
from zoneinfo import ZoneInfo

import pytest

from src.errors import ConflictError, ForbiddenError, RuleViolationError
from src.models import Booking, BookingStatus, Resource, utc_now
from src.services.bookings import BookingService, check_time_rules
from src.services.resources import ResourceService
from tests.unit.fakes import (
    FakeBookingRepository,
    FakeCalendar,
    FakeIdempotencyRepository,
    FakeResourceRepository,
    FakeSession,
    FakeUserRepository,
)

MSK = ZoneInfo("Europe/Moscow")
NOW = datetime(2030, 1, 1, 9, 0, tzinfo=UTC)
ALICE = 1
BOB = 2


def next_weekday(weekday: int) -> date:
    """Ближайший указанный день недели не раньше чем через неделю. 0 — понедельник."""
    day = date.today() + timedelta(days=7)
    while day.weekday() != weekday:
        day += timedelta(days=1)
    return day


def at(hour: int, day: date | None = None) -> datetime:
    day = day or next_weekday(0)
    return datetime(day.year, day.month, day.day, hour, tzinfo=MSK)


def make_service(calendar=None) -> BookingService:
    return BookingService(
        session=FakeSession(),
        bookings=FakeBookingRepository(),
        resources=FakeResourceRepository(Resource(name="Эверест", capacity=6, is_active=True)),
        users=FakeUserRepository(),
        idempotency=FakeIdempotencyRepository(),
        calendar=calendar or FakeCalendar(),
        timezone=MSK,
        pending_lifetime=timedelta(minutes=15),
    )


async def book(service, start: datetime, end: datetime, user_id: int = ALICE) -> Booking:
    return await service.create(user_id, uuid4(), 1, start, end, None)


@pytest.mark.parametrize("minutes", [15, 8 * 60])
def test_duration_limits_are_inclusive(minutes):
    start = NOW + timedelta(hours=1)
    check_time_rules(start, start + timedelta(minutes=minutes), NOW)


@pytest.mark.parametrize("minutes", [-60, 0, 14, 8 * 60 + 1])
def test_wrong_duration_is_rejected(minutes):
    start = NOW + timedelta(hours=1)
    with pytest.raises(RuleViolationError) as error:
        check_time_rules(start, start + timedelta(minutes=minutes), NOW)
    assert [detail.field for detail in error.value.details] == ["ends_at"]


def test_all_problems_are_reported_at_once():
    start = NOW - timedelta(minutes=7)
    with pytest.raises(RuleViolationError) as error:
        check_time_rules(start, start + timedelta(hours=9), NOW)
    fields = [detail.field for detail in error.value.details]
    assert fields == ["starts_at", "starts_at", "ends_at"]


@pytest.mark.asyncio
async def test_booking_over_midnight_checks_both_days():
    """С вечера пятницы на субботу нельзя: суббота нерабочая."""
    friday = next_weekday(4)
    with pytest.raises(RuleViolationError) as error:
        await book(make_service(), at(22, friday), at(22, friday) + timedelta(hours=4))
    assert error.value.code == "NON_WORKING_DAY"


@pytest.mark.asyncio
async def test_booking_until_midnight_takes_one_day():
    calendar = FakeCalendar()
    friday = next_weekday(4)
    await book(make_service(calendar), at(22, friday), at(22, friday) + timedelta(hours=2))
    assert calendar.asked == [friday]


@pytest.mark.asyncio
async def test_repeat_with_same_key_returns_same_booking():
    service = make_service()
    key = uuid4()
    first = await service.create(ALICE, key, 1, at(10), at(11), None)
    # То же самое время, но записанное в UTC
    second = await service.create(
        ALICE, key, 1, at(10).astimezone(UTC), at(11).astimezone(UTC), None
    )
    assert second is first


@pytest.mark.asyncio
async def test_same_key_of_another_user_is_independent():
    service = make_service()
    key = uuid4()
    first = await service.create(ALICE, key, 1, at(10), at(11), None)
    second = await service.create(BOB, key, 1, at(12), at(13), None)
    assert second.id != first.id


@pytest.mark.asyncio
async def test_expired_booking_cannot_be_confirmed():
    service = make_service()
    booking = await book(service, at(10), at(11))
    booking.created_at = utc_now() - timedelta(minutes=16)
    with pytest.raises(ConflictError) as error:
        await service.confirm(ALICE, booking.id)
    assert error.value.code == "INVALID_STATE"
    assert booking.status == BookingStatus.PENDING


@pytest.mark.asyncio
async def test_started_booking_cannot_be_cancelled():
    service = make_service()
    booking = await book(service, at(10), at(11))
    booking.starts_at = utc_now() - timedelta(minutes=1)
    with pytest.raises(ConflictError) as error:
        await service.cancel(ALICE, booking.id)
    assert error.value.code == "INVALID_STATE"


@pytest.mark.asyncio
async def test_other_user_cannot_see_booking():
    service = make_service()
    booking = await book(service, at(10), at(11))
    with pytest.raises(ForbiddenError):
        await service.get(BOB, booking.id)


@pytest.mark.asyncio
async def test_free_slots_are_gaps_between_bookings():
    day = next_weekday(0)
    bookings = FakeBookingRepository(
        Booking(resource_id=1, user_id=1, starts_at=at(10), ends_at=at(11), status="pending"),
        Booking(resource_id=1, user_id=1, starts_at=at(11), ends_at=at(12), status="confirmed"),
        Booking(resource_id=1, user_id=1, starts_at=at(15), ends_at=at(16), status="cancelled"),
    )
    resources = FakeResourceRepository(Resource(name="Эверест", capacity=6, is_active=True))
    service = ResourceService(FakeSession(), resources, bookings, MSK)

    slots = await service.get_free_slots(1, day)

    assert slots == [(at(0), at(10)), (at(12), at(0) + timedelta(days=1))]
