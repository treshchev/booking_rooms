from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy.ext.asyncio import AsyncSession

from src.errors import NotFoundError
from src.models import Resource
from src.repositories.bookings import BookingRepository
from src.repositories.resources import ResourceRepository


class ResourceService:
    def __init__(
        self,
        session: AsyncSession,
        resources: ResourceRepository,
        bookings: BookingRepository,
        timezone: ZoneInfo,
    ) -> None:
        self._session = session
        self._resources = resources
        self._bookings = bookings
        self._timezone = timezone

    async def create(self, name: str, capacity: int, is_active: bool) -> Resource:
        resource = Resource(name=name, capacity=capacity, is_active=is_active)
        async with self._session.begin():
            await self._resources.add(resource)
        return resource

    async def get(self, resource_id: int) -> Resource:
        resource = await self._resources.get(resource_id)
        if resource is None:
            raise NotFoundError("Переговорка не найдена")
        return resource

    async def list_page(
        self, limit: int, offset: int, is_active: bool | None
    ) -> tuple[list[Resource], int]:
        return await self._resources.list_page(limit, offset, is_active=is_active)

    async def get_free_slots(self, resource_id: int, day: date) -> list[tuple[datetime, datetime]]:
        """Промежутки между активными бронями в пределах суток по времени компании."""
        resource = await self.get(resource_id)
        if not resource.is_active:
            return []

        day_start = datetime.combine(day, time(0), tzinfo=self._timezone).astimezone(UTC)
        day_end = day_start + timedelta(days=1)

        slots = []
        free_from = day_start
        for booking in await self._bookings.list_active_between(resource_id, day_start, day_end):
            if booking.starts_at > free_from:
                slots.append((free_from, booking.starts_at))
            free_from = booking.ends_at
        if free_from < day_end:
            slots.append((free_from, day_end))
        return slots
