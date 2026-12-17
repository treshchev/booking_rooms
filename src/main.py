"""Сборка приложения: что создаётся при старте и закрывается при остановке."""

import asyncio
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, suppress
from pathlib import Path

import httpx
import yaml
from fastapi import FastAPI
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from src.background import run_expiration
from src.calendar_client import CalendarClient
from src.config import get_settings
from src.dependencies import build_booking_service
from src.error_handlers import register_error_handlers
from src.routers import auth, bookings, equipment, resources, system

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")

API_PREFIX = "/api/v1"
CONTRACT_PATH = Path(__file__).parent.parent / "openapi.yaml"


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()
    engine = create_async_engine(settings.database_url)
    session_factory = async_sessionmaker(engine, expire_on_commit=False)
    timeout = httpx.Timeout(
        settings.calendar_read_timeout_seconds, connect=settings.calendar_connect_timeout_seconds
    )

    async with httpx.AsyncClient(base_url=settings.calendar_base_url, timeout=timeout) as http:
        calendar = CalendarClient(
            http, settings.calendar_attempts, settings.calendar_retry_delay_seconds
        )
        app.state.session_factory = session_factory
        app.state.calendar = calendar

        async def cancel_expired() -> int:
            async with session_factory() as session:
                return await build_booking_service(session, calendar, settings).cancel_expired()

        task = asyncio.create_task(
            run_expiration(cancel_expired, settings.expiration_check_seconds)
        )
        yield
        task.cancel()
        with suppress(asyncio.CancelledError):
            await task

    await engine.dispose()


def load_contract() -> dict:
    """Swagger показывает сам контракт, поэтому разойтись с ним не может."""
    return yaml.safe_load(CONTRACT_PATH.read_text(encoding="utf-8"))


def create_app() -> FastAPI:
    app = FastAPI(title="Meeting Room Booking API", lifespan=lifespan)
    for module in (auth, resources, bookings, equipment, system):
        app.include_router(module.router, prefix=API_PREFIX)
    register_error_handlers(app)
    app.openapi = load_contract
    return app


app = create_app()
