"""Сборка сервисов и общие параметры эндпоинтов."""

from collections.abc import AsyncIterator
from datetime import timedelta
from typing import Annotated

from fastapi import Depends, Path, Query, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from src.calendar_client import CalendarClient
from src.config import Settings, get_settings
from src.errors import ForbiddenError, UnauthorizedError
from src.repositories.bookings import BookingRepository
from src.repositories.equipment import EquipmentRepository
from src.repositories.idempotency import IdempotencyRepository
from src.repositories.resources import ResourceRepository
from src.repositories.users import UserRepository
from src.schemas import MAX_BIGINT, Pagination
from src.security import CurrentUser, read_token
from src.services.auth import AuthService
from src.services.bookings import BookingService
from src.services.equipment import EquipmentService
from src.services.resources import ResourceService

MAX_LIMIT = 100
MAX_OFFSET = 2**31 - 1  # больше не помещается в параметр запроса к базе


async def get_session(request: Request) -> AsyncIterator[AsyncSession]:
    """Одна сессия на запрос. Транзакции открывает и закрывает сервис."""
    async with request.app.state.session_factory() as session:
        yield session


SessionDep = Annotated[AsyncSession, Depends(get_session)]
SettingsDep = Annotated[Settings, Depends(get_settings)]


def build_booking_service(
    session: AsyncSession, calendar: CalendarClient, settings: Settings
) -> BookingService:
    """Отдельная функция, потому что сервис нужен ещё и фоновой задаче."""
    return BookingService(
        session=session,
        bookings=BookingRepository(session),
        resources=ResourceRepository(session),
        users=UserRepository(session),
        idempotency=IdempotencyRepository(session),
        calendar=calendar,
        timezone=settings.company_timezone,
        pending_lifetime=timedelta(minutes=settings.pending_lifetime_minutes),
    )


def get_booking_service(
    request: Request, session: SessionDep, settings: SettingsDep
) -> BookingService:
    return build_booking_service(session, request.app.state.calendar, settings)


def get_resource_service(session: SessionDep, settings: SettingsDep) -> ResourceService:
    return ResourceService(
        session, ResourceRepository(session), BookingRepository(session), settings.company_timezone
    )


def get_equipment_service(session: SessionDep) -> EquipmentService:
    return EquipmentService(
        session,
        EquipmentRepository(session),
        ResourceRepository(session),
        BookingRepository(session),
    )


def get_auth_service(session: SessionDep, settings: SettingsDep) -> AuthService:
    return AuthService(UserRepository(session), settings.jwt_secret, settings.jwt_lifetime_minutes)


BookingServiceDep = Annotated[BookingService, Depends(get_booking_service)]
ResourceServiceDep = Annotated[ResourceService, Depends(get_resource_service)]
EquipmentServiceDep = Annotated[EquipmentService, Depends(get_equipment_service)]
AuthServiceDep = Annotated[AuthService, Depends(get_auth_service)]


# auto_error=False: об отсутствии токена сообщаем своей ошибкой в формате контракта
bearer = HTTPBearer(auto_error=False)


async def get_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
    settings: SettingsDep,
) -> CurrentUser:
    if credentials is None:
        raise UnauthorizedError("Нужен токен доступа")
    return read_token(credentials.credentials, settings.jwt_secret)


CurrentUserDep = Annotated[CurrentUser, Depends(get_current_user)]


async def require_admin(user: CurrentUserDep) -> None:
    if user.role != "admin":
        raise ForbiddenError("Операция доступна только администратору")


class Page:
    """Параметры limit и offset. Слишком большой limit приводится к максимуму."""

    def __init__(
        self,
        limit: Annotated[int, Query(ge=1)] = 20,
        offset: Annotated[int, Query(ge=0, le=MAX_OFFSET)] = 0,
    ) -> None:
        self.limit = min(limit, MAX_LIMIT)
        self.offset = offset

    def describe(self, total: int) -> Pagination:
        return Pagination(
            total=total,
            limit=self.limit,
            offset=self.offset,
            has_more=self.offset + self.limit < total,
        )


PageDep = Annotated[Page, Depends()]
IdPath = Annotated[int, Path(ge=1, le=MAX_BIGINT)]
IdQuery = Annotated[int | None, Query(ge=1, le=MAX_BIGINT)]
