from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Header, Query, Request, Response
from pydantic import AwareDatetime

from src import schemas
from src.dependencies import BookingServiceDep, CurrentUserDep, IdPath, IdQuery, PageDep
from src.models import BookingStatus
from src.repositories.bookings import BookingFilter

router = APIRouter(prefix="/bookings", tags=["bookings"])


@router.get("", operation_id="listBookings", response_model=schemas.BookingList)
async def list_bookings(
    user: CurrentUserDep,
    page: PageDep,
    service: BookingServiceDep,
    resource_id: IdQuery = None,
    status: Annotated[BookingStatus | None, Query()] = None,
    starts_from: Annotated[AwareDatetime | None, Query(alias="from")] = None,
    starts_to: Annotated[AwareDatetime | None, Query(alias="to")] = None,
    sort: Annotated[str, Query()] = "starts_at",
):
    filters = BookingFilter(
        user_id=user.id,
        resource_id=resource_id,
        status=status,
        starts_from=starts_from,
        starts_to=starts_to,
    )
    bookings, total = await service.list_page(filters, sort, page.limit, page.offset)
    return {"data": bookings, "pagination": page.describe(total)}


@router.post("", operation_id="createBooking", status_code=201, response_model=schemas.Booking)
async def create_booking(
    body: schemas.CreateBookingRequest,
    idempotency_key: Annotated[UUID, Header()],
    user: CurrentUserDep,
    service: BookingServiceDep,
    request: Request,
    response: Response,
):
    booking = await service.create(
        user_id=user.id,
        key=idempotency_key,
        resource_id=body.resource_id,
        starts_at=body.starts_at,
        ends_at=body.ends_at,
        comment=body.comment,
    )
    response.headers["Location"] = f"{request.url.path}/{booking.id}"
    return booking


@router.get("/{booking_id}", operation_id="getBooking", response_model=schemas.Booking)
async def get_booking(booking_id: IdPath, user: CurrentUserDep, service: BookingServiceDep):
    return await service.get(user.id, booking_id)


@router.post("/{booking_id}/confirm", operation_id="confirmBooking", response_model=schemas.Booking)
async def confirm_booking(booking_id: IdPath, user: CurrentUserDep, service: BookingServiceDep):
    return await service.confirm(user.id, booking_id)


@router.post("/{booking_id}/cancel", operation_id="cancelBooking", response_model=schemas.Booking)
async def cancel_booking(booking_id: IdPath, user: CurrentUserDep, service: BookingServiceDep):
    return await service.cancel(user.id, booking_id)
