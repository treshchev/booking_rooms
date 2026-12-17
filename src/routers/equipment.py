from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request, Response

from src import schemas
from src.dependencies import (
    EquipmentServiceDep,
    IdPath,
    IdQuery,
    PageDep,
    get_current_user,
    require_admin,
)
from src.models import EquipmentKind

router = APIRouter(
    prefix="/equipment", tags=["equipment"], dependencies=[Depends(get_current_user)]
)


@router.get("", operation_id="listEquipment", response_model=schemas.EquipmentList)
async def list_equipment(
    page: PageDep,
    service: EquipmentServiceDep,
    kind: Annotated[EquipmentKind | None, Query()] = None,
    resource_id: IdQuery = None,
):
    items, total = await service.list_page(page.limit, page.offset, kind, resource_id)
    return {"data": items, "pagination": page.describe(total)}


@router.post(
    "",
    operation_id="createEquipment",
    status_code=201,
    response_model=schemas.Equipment,
    dependencies=[Depends(require_admin)],
)
async def create_equipment(
    body: schemas.CreateEquipmentRequest,
    service: EquipmentServiceDep,
    request: Request,
    response: Response,
):
    equipment = await service.create(body.name, body.kind)
    response.headers["Location"] = f"{request.url.path}/{equipment.id}"
    return equipment


# Объявлен раньше /{equipment_id}, иначе "resources" будет разобрано как идентификатор
@router.get(
    "/resources", operation_id="listResourcesByEquipment", response_model=schemas.ResourceList
)
async def list_resources_by_equipment(
    kind: Annotated[EquipmentKind, Query()], page: PageDep, service: EquipmentServiceDep
):
    resources, total = await service.list_resources(kind, page.limit, page.offset)
    return {"data": resources, "pagination": page.describe(total)}


@router.get("/{equipment_id}", operation_id="getEquipment", response_model=schemas.Equipment)
async def get_equipment(equipment_id: IdPath, service: EquipmentServiceDep):
    return await service.get(equipment_id)


@router.post(
    "/{equipment_id}/attach",
    operation_id="attachEquipment",
    response_model=schemas.Equipment,
    dependencies=[Depends(require_admin)],
)
async def attach_equipment(
    equipment_id: IdPath, body: schemas.AttachEquipmentRequest, service: EquipmentServiceDep
):
    return await service.attach(equipment_id, body.resource_id)


@router.post(
    "/{equipment_id}/detach",
    operation_id="detachEquipment",
    response_model=schemas.Equipment,
    dependencies=[Depends(require_admin)],
)
async def detach_equipment(equipment_id: IdPath, service: EquipmentServiceDep):
    return await service.detach(equipment_id)
