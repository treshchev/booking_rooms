import hashlib
import json
from datetime import UTC, date, datetime, timedelta
from uuid import UUID
from zoneinfo import ZoneInfo

from sqlalchemy.ext.asyncio import AsyncSession

from src.calendar_client import CalendarClient
from src.errors import (
    ConflictError,
    ErrorDetail,
    ForbiddenError,
    InvalidRequestError,
    NotFoundError,
    RuleViolationError,
    SlotTakenError,
)
from src.models import Booking, BookingStatus, IdempotencyKey, Resource, utc_now
from src.repositories.bookings import BookingFilter, BookingRepository
from src.repositories.idempotency import IdempotencyRepository
from src.repositories.resources import ResourceRepository
from src.repositories.users import UserRepository

MIN_DURATION = timedelta(minutes=15)
MAX_DURATION = timedelta(hours=8)
START_STEP_MINUTES = 15
MAX_ACTIVE_BOOKINGS = 5
SORT_FIELDS = ("starts_at", "created_at")


def check_time_rules(starts_at: datetime, ends_at: datetime, now: datetime) -> None:
    """Собирает все нарушения сразу, чтобы клиент исправил их за один раз."""
    problems = []
    if starts_at <= now:
        problems.append(("starts_at", "Бронировать можно только будущее время"))
    if starts_at.minute % START_STEP_MINUTES or starts_at.second or starts_at.microsecond:
        problems.append(("starts_at", "Начало брони должно быть кратно 15 минутам"))
    if ends_at <= starts_at:
        problems.append(("ends_at", "Конец брони должен быть позже начала"))
    elif ends_at - starts_at < MIN_DURATION:
        problems.append(("ends_at", "Длительность брони не может быть меньше 15 минут"))
    elif ends_at - starts_at > MAX_DURATION:
        problems.append(("ends_at", "Длительность брони не может превышать 8 часов"))

    if problems:
        details = [ErrorDetail(field, "business_rule", message) for field, message in problems]
        raise RuleViolationError("Некорректные данные запроса", "VALIDATION_ERROR", details)


def hash_request(
    resource_id: int, starts_at: datetime, ends_at: datetime, comment: str | None
) -> str:
    body = json.dumps([resource_id, starts_at.isoformat(), ends_at.isoformat(), comment])
    return hashlib.sha256(body.encode()).hexdigest()


def check_resource(resource: Resource | None) -> None:
    if resource is None:
        raise NotFoundError("Переговорка не найдена")
    if not resource.is_active:
        raise ConflictError("Переговорка не активна", "RESOURCE_INACTIVE")


def check_owner(booking: Booking | None, user_id: int) -> None:
    if booking is None:
        raise NotFoundError("Бронь не найдена")
    if booking.user_id != user_id:
        raise ForbiddenError("Операция доступна только владельцу брони")


class BookingService:
    def __init__(
        self,
        session: AsyncSession,
        bookings: BookingRepository,
        resources: ResourceRepository,
        users: UserRepository,
        idempotency: IdempotencyRepository,
        calendar: CalendarClient,
        timezone: ZoneInfo,
        pending_lifetime: timedelta,
    ) -> None:
        self._session = session
        self._bookings = bookings
        self._resources = resources
        self._users = users
        self._idempotency = idempotency
        self._calendar = calendar
        self._timezone = timezone
        self._pending_lifetime = pending_lifetime

    async def create(
        self,
        user_id: int,
        key: UUID,
        resource_id: int,
        starts_at: datetime,
        ends_at: datetime,
        comment: str | None,
    ) -> Booking:
        starts_at = starts_at.astimezone(UTC)
        ends_at = ends_at.astimezone(UTC)
        request_hash = hash_request(resource_id, starts_at, ends_at, comment)

        # Первая транзакция: только чтение
        async with self._session.begin():
            repeated = await self._find_repeated(user_id, key, request_hash)
            if repeated is not None:
                return repeated
            check_time_rules(starts_at, ends_at, utc_now())
            check_resource(await self._resources.get(resource_id))

        # Календарь опрашиваем вне транзакции, чтобы не держать соединение с базой
        stale = await self._check_working_days(starts_at, ends_at)

        # Вторая транзакция: проверки и запись вместе
        async with self._session.begin():
            # Порядок блокировок всегда один: сотрудник, потом переговорка
            await self._users.lock(user_id)
            repeated = await self._find_repeated(user_id, key, request_hash)
            if repeated is not None:
                return repeated
            check_resource(await self._resources.get_for_update(resource_id))

            if await self._bookings.list_active_between(resource_id, starts_at, ends_at):
                raise SlotTakenError
            active = await self._bookings.count_active_for_user(user_id, utc_now())
            if active >= MAX_ACTIVE_BOOKINGS:
                raise ConflictError(
                    f"Нельзя иметь больше {MAX_ACTIVE_BOOKINGS} активных броней",
                    "BOOKING_LIMIT_REACHED",
                )

            booking = Booking(
                resource_id=resource_id,
                user_id=user_id,
                starts_at=starts_at,
                ends_at=ends_at,
                comment=comment,
                status=BookingStatus.PENDING,
                calendar_data_stale=stale,
            )
            await self._bookings.add(booking)
            await self._idempotency.add(
                IdempotencyKey(
                    user_id=user_id, key=key, request_hash=request_hash, booking_id=booking.id
                )
            )
        return booking

    async def get(self, user_id: int, booking_id: int) -> Booking:
        booking = await self._bookings.get(booking_id)
        check_owner(booking, user_id)
        return booking

    async def list_page(
        self, filters: BookingFilter, sort: str, limit: int, offset: int
    ) -> tuple[list[Booking], int]:
        field = sort.removeprefix("-")
        if field not in SORT_FIELDS:
            raise InvalidRequestError("Недопустимое значение параметра sort")
        return await self._bookings.list_page(filters, field, sort.startswith("-"), limit, offset)

    async def confirm(self, user_id: int, booking_id: int) -> Booking:
        async with self._session.begin():
            booking = await self._bookings.get_for_update(booking_id)
            check_owner(booking, user_id)
            if booking.status != BookingStatus.PENDING:
                raise ConflictError("Подтвердить можно только бронь в pending", "INVALID_STATE")
            # Фоновая задача могла ещё не дойти до просроченной брони
            if booking.created_at <= utc_now() - self._pending_lifetime:
                raise ConflictError("Срок подтверждения брони истёк", "INVALID_STATE")
            booking.status = BookingStatus.CONFIRMED
        return booking

    async def cancel(self, user_id: int, booking_id: int) -> Booking:
        async with self._session.begin():
            booking = await self._bookings.get_for_update(booking_id)
            check_owner(booking, user_id)
            if booking.status == BookingStatus.CANCELLED:
                raise ConflictError("Бронь уже отменена", "INVALID_STATE")
            if booking.starts_at <= utc_now():
                raise ConflictError("Нельзя отменить начавшуюся бронь", "INVALID_STATE")
            booking.status = BookingStatus.CANCELLED
        return booking

    async def cancel_expired(self) -> int:
        """Отменяет брони, которые не подтвердили вовремя. Вызывается фоновой задачей."""
        async with self._session.begin():
            return await self._bookings.cancel_pending_created_before(
                utc_now() - self._pending_lifetime
            )

    async def _find_repeated(self, user_id: int, key: UUID, request_hash: str) -> Booking | None:
        record = await self._idempotency.get(user_id, key)
        if record is None:
            return None
        if record.request_hash != request_hash:
            raise ConflictError(
                "Этот Idempotency-Key уже использован с другим телом запроса",
                "IDEMPOTENCY_MISMATCH",
            )
        return await self._bookings.get(record.booking_id)

    async def _check_working_days(self, starts_at: datetime, ends_at: datetime) -> bool:
        """Проверяет все дни брони. Возвращает True, если ответ приблизительный."""
        stale = False
        for day in self._booking_days(starts_at, ends_at):
            is_working, is_stale = await self._calendar.is_working_day(day)
            if not is_working:
                detail = ErrorDetail("starts_at", "business_rule", f"{day} — нерабочий день")
                raise RuleViolationError(
                    "Бронировать можно только рабочие дни", "NON_WORKING_DAY", [detail]
                )
            stale = stale or is_stale
        return stale

    def _booking_days(self, starts_at: datetime, ends_at: datetime) -> list[date]:
        """Один день или два, если бронь переходит через полночь."""
        first = starts_at.astimezone(self._timezone).date()
        # Конец интервала в бронь не входит: 22:00-00:00 занимает один день
        last = (ends_at - timedelta(microseconds=1)).astimezone(self._timezone).date()
        return [first] if first == last else [first, last]
