"""Замены базы и календаря: данные лежат в обычных списках и словарях."""

from contextlib import asynccontextmanager

from src.models import ACTIVE_STATUSES, utc_now


class FakeSession:
    @asynccontextmanager
    async def begin(self):
        yield


class FakeRepository:
    """Общая часть: раздаёт id и ищет по ним."""

    def __init__(self, *items) -> None:
        self.items = []
        for item in items:
            self._save(item)

    def _save(self, item) -> None:
        item.id = len(self.items) + 1
        item.created_at = item.created_at or utc_now()
        self.items.append(item)

    async def add(self, item) -> None:
        self._save(item)

    async def get(self, item_id):
        return next((item for item in self.items if item.id == item_id), None)

    async def get_for_update(self, item_id):
        return await self.get(item_id)


class FakeResourceRepository(FakeRepository):
    pass


class FakeEquipmentRepository(FakeRepository):
    pass


class FakeBookingRepository(FakeRepository):
    def _active(self):
        return [item for item in self.items if item.status in ACTIVE_STATUSES]

    async def list_active_between(self, resource_id, starts_at, ends_at):
        found = [
            item
            for item in self._active()
            if item.resource_id == resource_id
            and item.starts_at < ends_at
            and item.ends_at > starts_at
        ]
        return sorted(found, key=lambda item: item.starts_at)

    async def count_active_for_user(self, user_id, now):
        return sum(item.user_id == user_id and item.ends_at > now for item in self._active())

    async def count_active_for_resource(self, resource_id, now):
        return sum(
            item.resource_id == resource_id and item.ends_at > now for item in self._active()
        )


class FakeUserRepository:
    async def lock(self, user_id):
        pass


class FakeIdempotencyRepository:
    def __init__(self) -> None:
        self.records = {}

    async def get(self, user_id, key):
        return self.records.get((user_id, key))

    async def add(self, record):
        self.records[record.user_id, record.key] = record


class FakeCalendar:
    """Рабочие дни — понедельник-пятница."""

    def __init__(self, stale: bool = False) -> None:
        self.stale = stale
        self.asked = []

    async def is_working_day(self, day):
        self.asked.append(day)
        return day.weekday() < 5, self.stale
