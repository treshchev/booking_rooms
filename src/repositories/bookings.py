from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from src.errors import SlotTakenError
from src.models import ACTIVE_STATUSES, Booking, BookingStatus


@dataclass
class BookingFilter:
    user_id: int
    resource_id: int | None = None
    status: str | None = None
    starts_from: datetime | None = None
    starts_to: datetime | None = None


class BookingRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def add(self, booking: Booking) -> None:
        self._session.add(booking)
        try:
            await self._session.flush()
        except IntegrityError as error:
            if "bookings_no_overlap" in str(error.orig):
                raise SlotTakenError from error
            raise

    async def get(self, booking_id: int) -> Booking | None:
        return await self._session.get(Booking, booking_id)

    async def get_for_update(self, booking_id: int) -> Booking | None:
        """Читает бронь и блокирует строку до конца транзакции."""
        return await self._session.get(
            Booking, booking_id, with_for_update=True, populate_existing=True
        )

    async def list_page(
        self, filters: BookingFilter, sort_field: str, descending: bool, limit: int, offset: int
    ) -> tuple[list[Booking], int]:
        query = select(Booking).where(Booking.user_id == filters.user_id)
        if filters.resource_id is not None:
            query = query.where(Booking.resource_id == filters.resource_id)
        if filters.status is not None:
            query = query.where(Booking.status == filters.status)
        if filters.starts_from is not None:
            query = query.where(Booking.starts_at >= filters.starts_from)
        if filters.starts_to is not None:
            query = query.where(Booking.starts_at < filters.starts_to)

        total = await self._session.scalar(select(func.count()).select_from(query.subquery()))

        column = Booking.created_at if sort_field == "created_at" else Booking.starts_at
        # id вторым полем: при равном времени порядок страниц остаётся постоянным
        order = (column.desc(), Booking.id.desc()) if descending else (column, Booking.id)
        page = await self._session.scalars(query.order_by(*order).limit(limit).offset(offset))
        return list(page), total

    async def list_active_between(
        self, resource_id: int, starts_at: datetime, ends_at: datetime
    ) -> list[Booking]:
        """Активные брони переговорки, которые пересекают интервал [starts_at, ends_at)."""
        result = await self._session.scalars(
            select(Booking)
            .where(
                Booking.resource_id == resource_id,
                Booking.status.in_(ACTIVE_STATUSES),
                Booking.starts_at < ends_at,
                Booking.ends_at > starts_at,
            )
            .order_by(Booking.starts_at)
        )
        return list(result)

    async def count_active_for_user(self, user_id: int, now: datetime) -> int:
        return await self._session.scalar(
            select(func.count())
            .select_from(Booking)
            .where(
                Booking.user_id == user_id,
                Booking.status.in_(ACTIVE_STATUSES),
                Booking.ends_at > now,
            )
        )

    async def count_active_for_resource(self, resource_id: int, now: datetime) -> int:
        return await self._session.scalar(
            select(func.count())
            .select_from(Booking)
            .where(
                Booking.resource_id == resource_id,
                Booking.status.in_(ACTIVE_STATUSES),
                Booking.ends_at > now,
            )
        )

    async def cancel_pending_created_before(self, created_before: datetime) -> int:
        result = await self._session.execute(
            update(Booking)
            .where(
                Booking.status == BookingStatus.PENDING,
                Booking.created_at <= created_before,
            )
            .values(status=BookingStatus.CANCELLED)
        )
        return result.rowcount
