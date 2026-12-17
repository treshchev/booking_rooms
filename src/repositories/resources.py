from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.models import Equipment, Resource


class ResourceRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def add(self, resource: Resource) -> None:
        self._session.add(resource)
        await self._session.flush()

    async def get(self, resource_id: int) -> Resource | None:
        return await self._session.get(Resource, resource_id)

    async def get_for_update(self, resource_id: int) -> Resource | None:
        """Читает переговорку и блокирует строку до конца транзакции."""
        return await self._session.get(
            Resource, resource_id, with_for_update=True, populate_existing=True
        )

    async def list_page(
        self,
        limit: int,
        offset: int,
        is_active: bool | None = None,
        equipment_kind: str | None = None,
    ) -> tuple[list[Resource], int]:
        query = select(Resource)
        if is_active is not None:
            query = query.where(Resource.is_active == is_active)
        if equipment_kind is not None:
            # exists, а не join: два проектора в комнате не дадут её в списке дважды
            query = query.where(
                select(Equipment.id)
                .where(Equipment.resource_id == Resource.id, Equipment.kind == equipment_kind)
                .exists()
            )

        total = await self._session.scalar(select(func.count()).select_from(query.subquery()))
        page = await self._session.scalars(query.order_by(Resource.id).limit(limit).offset(offset))
        return list(page), total
