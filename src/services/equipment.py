from sqlalchemy.ext.asyncio import AsyncSession

from src.errors import ConflictError, NotFoundError
from src.models import Equipment, Resource, utc_now
from src.repositories.bookings import BookingRepository
from src.repositories.equipment import EquipmentRepository
from src.repositories.resources import ResourceRepository
from src.services.bookings import check_resource


def check_equipment(equipment: Equipment | None) -> None:
    if equipment is None:
        raise NotFoundError("Оборудование не найдено")


class EquipmentService:
    def __init__(
        self,
        session: AsyncSession,
        equipment: EquipmentRepository,
        resources: ResourceRepository,
        bookings: BookingRepository,
    ) -> None:
        self._session = session
        self._equipment = equipment
        self._resources = resources
        self._bookings = bookings

    async def create(self, name: str, kind: str) -> Equipment:
        equipment = Equipment(name=name, kind=kind)
        async with self._session.begin():
            await self._equipment.add(equipment)
        return equipment

    async def get(self, equipment_id: int) -> Equipment:
        equipment = await self._equipment.get(equipment_id)
        check_equipment(equipment)
        return equipment

    async def list_page(
        self, limit: int, offset: int, kind: str | None, resource_id: int | None
    ) -> tuple[list[Equipment], int]:
        return await self._equipment.list_page(limit, offset, kind, resource_id)

    async def list_resources(
        self, kind: str, limit: int, offset: int
    ) -> tuple[list[Resource], int]:
        """Переговорки, в которых есть оборудование указанного вида."""
        return await self._resources.list_page(limit, offset, equipment_kind=kind)

    async def attach(self, equipment_id: int, resource_id: int) -> Equipment:
        async with self._session.begin():
            equipment = await self._equipment.get_for_update(equipment_id)
            check_equipment(equipment)
            check_resource(await self._resources.get_for_update(resource_id))
            if equipment.resource_id is not None:
                raise ConflictError("Оборудование уже стоит в переговорке", "EQUIPMENT_IN_USE")
            equipment.resource_id = resource_id
        return equipment

    async def detach(self, equipment_id: int) -> Equipment:
        async with self._session.begin():
            equipment = await self._equipment.get_for_update(equipment_id)
            check_equipment(equipment)
            if equipment.resource_id is None:
                raise ConflictError("Оборудование не стоит в переговорке", "INVALID_STATE")
            # Пока строка переговорки заблокирована, новая бронь в ней не появится
            await self._resources.get_for_update(equipment.resource_id)
            if await self._bookings.count_active_for_resource(equipment.resource_id, utc_now()):
                raise ConflictError(
                    "В переговорке есть активные брони, забрать оборудование нельзя",
                    "EQUIPMENT_RESERVED",
                )
            equipment.resource_id = None
        return equipment
