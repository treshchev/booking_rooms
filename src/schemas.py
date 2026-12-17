"""Схемы запросов и ответов. Соответствуют components/schemas в openapi.yaml."""

from datetime import date
from typing import Annotated, Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from src.models import BookingStatus, EquipmentKind

MAX_BIGINT = 2**63 - 1

Id = Annotated[int, Field(ge=1, le=MAX_BIGINT)]


class ResponseModel(BaseModel):
    """Ответ можно собрать прямо из объекта SQLAlchemy."""

    model_config = ConfigDict(from_attributes=True)


class TokenRequest(BaseModel):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=128)


class TokenResponse(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"


class HealthResponse(BaseModel):
    status: Literal["ok"] = "ok"


class Pagination(BaseModel):
    total: int
    limit: int
    offset: int
    has_more: bool


class CreateResourceRequest(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    capacity: int = Field(ge=1, le=500)
    is_active: bool = True


class Resource(ResponseModel):
    id: int
    name: str
    capacity: int
    is_active: bool
    created_at: AwareDatetime


class ResourceList(ResponseModel):
    data: list[Resource]
    pagination: Pagination


class AvailabilitySlot(BaseModel):
    starts_at: AwareDatetime
    ends_at: AwareDatetime


class AvailabilityResponse(BaseModel):
    resource_id: int
    date: date
    slots: list[AvailabilitySlot]


class CreateBookingRequest(BaseModel):
    resource_id: Id
    starts_at: AwareDatetime
    ends_at: AwareDatetime
    comment: str | None = Field(default=None, max_length=500)


class Booking(ResponseModel):
    id: int
    resource_id: int
    user_id: int
    starts_at: AwareDatetime
    ends_at: AwareDatetime
    status: BookingStatus
    comment: str | None
    created_at: AwareDatetime
    calendar_data_stale: bool = False


class BookingList(ResponseModel):
    data: list[Booking]
    pagination: Pagination


class CreateEquipmentRequest(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    kind: EquipmentKind


class AttachEquipmentRequest(BaseModel):
    resource_id: Id


class Equipment(ResponseModel):
    id: int
    name: str
    kind: EquipmentKind
    resource_id: int | None
    created_at: AwareDatetime


class EquipmentList(ResponseModel):
    data: list[Equipment]
    pagination: Pagination
