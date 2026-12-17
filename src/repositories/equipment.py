from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.models import Equipment


class EquipmentRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def add(self, equipment: Equipment) -> None:
        self._session.add(equipment)
        await self._session.flush()

    async def get(self, equipment_id: int) -> Equipment | None:
        return await self._session.get(Equipment, equipment_id)

    async def get_for_update(self, equipment_id: int) -> Equipment | None:
        """Читает оборудование и блокирует строку до конца транзакции."""
        return await self._session.get(
            Equipment, equipment_id, with_for_update=True, populate_existing=True
        )

    async def list_page(
        self, limit: int, offset: int, kind: str | None, resource_id: int | None
    ) -> tuple[list[Equipment], int]:
        query = select(Equipment)
        if kind is not None:
            query = query.where(Equipment.kind == kind)
        if resource_id is not None:
            query = query.where(Equipment.resource_id == resource_id)

        total = await self._session.scalar(select(func.count()).select_from(query.subquery()))
        page = await self._session.scalars(query.order_by(Equipment.id).limit(limit).offset(offset))
        return list(page), total
