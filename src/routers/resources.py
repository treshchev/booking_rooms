from datetime import date as Date
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request, Response

from src import schemas
from src.dependencies import (
    IdPath,
    PageDep,
    ResourceServiceDep,
    get_current_user,
    require_admin,
)

router = APIRouter(
    prefix="/resources", tags=["resources"], dependencies=[Depends(get_current_user)]
)


@router.get("", operation_id="listResources", response_model=schemas.ResourceList)
async def list_resources(
    page: PageDep,
    service: ResourceServiceDep,
    is_active: Annotated[bool | None, Query()] = None,
):
    resources, total = await service.list_page(page.limit, page.offset, is_active)
    return {"data": resources, "pagination": page.describe(total)}


@router.post(
    "",
    operation_id="createResource",
    status_code=201,
    response_model=schemas.Resource,
    dependencies=[Depends(require_admin)],
)
async def create_resource(
    body: schemas.CreateResourceRequest,
    service: ResourceServiceDep,
    request: Request,
    response: Response,
):
    resource = await service.create(body.name, body.capacity, body.is_active)
    response.headers["Location"] = f"{request.url.path}/{resource.id}"
    return resource


@router.get("/{resource_id}", operation_id="getResource", response_model=schemas.Resource)
async def get_resource(resource_id: IdPath, service: ResourceServiceDep):
    return await service.get(resource_id)


@router.get("/{resource_id}/availability", operation_id="getResourceAvailability")
async def get_resource_availability(
    resource_id: IdPath, date: Annotated[Date, Query()], service: ResourceServiceDep
) -> schemas.AvailabilityResponse:
    slots = await service.get_free_slots(resource_id, date)
    return schemas.AvailabilityResponse(
        resource_id=resource_id,
        date=date,
        slots=[schemas.AvailabilitySlot(starts_at=start, ends_at=end) for start, end in slots],
    )
