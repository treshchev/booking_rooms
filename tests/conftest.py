"""Подготовка тестов, которые ходят в поднятый сервис по HTTP.

Выданные приёмочные тесты и их conftest лежат в tests/acceptance без изменений.
Здесь решаются два их противоречия с заданием:

1. Тесты создают брони от alice и не отменяют их, а по правилу 7 у сотрудника
   не больше 5 активных броней. Поэтому перед каждым тестом брони отменяются.
2. Тесты на сбой календаря берут тот же день, что и остальные, а он уже лежит
   в кэше сервиса. Поэтому для них подставляется день, который ещё не запрашивали.
"""

import random

import httpx
import pytest

from tests.acceptance import conftest as acceptance

HTTP_TEST_FOLDERS = {"acceptance", "integration"}


def cancel_active_bookings(username: str) -> None:
    credentials = {"username": username, "password": acceptance.USERS[username]}
    with httpx.Client(base_url=acceptance.BASE_URL, timeout=20.0) as client:
        token = client.post("/auth/token", json=credentials).json()["access_token"]
        client.headers["Authorization"] = f"Bearer {token}"
        for status in ("pending", "confirmed"):
            page = client.get("/bookings", params={"status": status, "limit": 100}).json()
            for booking in page["data"]:
                client.post(f"/bookings/{booking['id']}/cancel")


@pytest.fixture(autouse=True)
def prepare_http_test(request, monkeypatch):
    if request.node.path.parent.name not in HTTP_TEST_FOLDERS:
        return

    cancel_active_bookings("alice")
    cancel_active_bookings("bob")

    if "calendar" in request.fixturenames:
        fresh_day = acceptance.next_working_day(random.randint(30, 3000))
        monkeypatch.setattr(acceptance, "next_working_day", lambda: fresh_day)
