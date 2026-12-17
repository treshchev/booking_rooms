"""Приложение целиком: соответствие контракту и фоновая задача."""

import asyncio

import pytest
from sqlalchemy.exc import OperationalError

from src.background import run_expiration
from src.main import API_PREFIX, load_contract
from src.routers import auth, bookings, equipment, resources, system


def test_routes_match_contract():
    described = {
        (method.upper(), API_PREFIX + path, operation["operationId"])
        for path, methods in load_contract()["paths"].items()
        for method, operation in methods.items()
        if method != "parameters"
    }
    implemented = {
        (method, API_PREFIX + route.path, route.operation_id)
        for module in (auth, bookings, equipment, resources, system)
        for route in module.router.routes
        for method in route.methods
    }
    assert implemented == described


@pytest.mark.asyncio
async def test_expiration_survives_database_failure_and_stops():
    calls = []

    async def cancel_expired() -> int:
        calls.append(1)
        if len(calls) == 1:
            raise OperationalError("update", {}, Exception("database is down"))
        return 0

    task = asyncio.create_task(run_expiration(cancel_expired, interval_seconds=0))
    while len(calls) < 2:
        await asyncio.sleep(0)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
