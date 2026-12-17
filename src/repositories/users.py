from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.models import User


class UserRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_by_username(self, username: str) -> User | None:
        return await self._session.scalar(select(User).where(User.username == username))

    async def lock(self, user_id: int) -> None:
        """Второй запрос того же сотрудника подождёт, пока закончится первый."""
        await self._session.execute(select(User.id).where(User.id == user_id).with_for_update())
