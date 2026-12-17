from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from src.models import IdempotencyKey


class IdempotencyRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get(self, user_id: int, key: UUID) -> IdempotencyKey | None:
        return await self._session.get(IdempotencyKey, (user_id, key))

    async def add(self, record: IdempotencyKey) -> None:
        self._session.add(record)
        await self._session.flush()
