"""Клиент календаря. Вместо сети — httpx.MockTransport."""

import asyncio
from datetime import date

import httpx
import pytest

from src.calendar_client import CalendarClient

pytestmark = pytest.mark.asyncio

MONDAY = date(2030, 1, 7)
SATURDAY = date(2030, 1, 12)


class FakeCalendarServer:
    """Отдаёт ответы по очереди, последний повторяет. Исключение — обрыв связи."""

    def __init__(self, *answers) -> None:
        self.answers = list(answers)
        self.paths = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.paths.append(request.url.path)
        answer = self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]
        if isinstance(answer, Exception):
            raise answer
        return answer


def make_client(server: FakeCalendarServer) -> CalendarClient:
    http = httpx.AsyncClient(base_url="http://calendar", transport=httpx.MockTransport(server))
    return CalendarClient(http, attempts=3, retry_delay_seconds=0)


async def test_same_day_is_requested_once():
    server = FakeCalendarServer(httpx.Response(200, text="1"))
    client = make_client(server)
    # Сначала пять одновременных вопросов, потом ещё один из кэша
    answers = await asyncio.gather(*[client.is_working_day(MONDAY) for _ in range(5)])
    answers.append(await client.is_working_day(MONDAY))
    assert answers == [(False, False)] * 6
    assert server.paths == ["/20300107"]


@pytest.mark.parametrize("failure", [httpx.Response(503), httpx.ReadTimeout("slow")])
async def test_temporary_failure_is_retried(failure):
    server = FakeCalendarServer(failure, httpx.Response(200, text="0"))
    assert await make_client(server).is_working_day(MONDAY) == (True, False)
    assert len(server.paths) == 2


async def test_client_error_is_not_retried():
    server = FakeCalendarServer(httpx.Response(404))
    assert await make_client(server).is_working_day(MONDAY) == (True, True)
    assert len(server.paths) == 1


@pytest.mark.parametrize("day, is_working", [(MONDAY, True), (SATURDAY, False)])
async def test_outage_uses_weekday_rule(day, is_working):
    server = FakeCalendarServer(httpx.ConnectError("down"))
    assert await make_client(server).is_working_day(day) == (is_working, True)
    assert len(server.paths) == 3


async def test_approximate_answer_is_not_cached():
    server = FakeCalendarServer(*[httpx.Response(500)] * 3, httpx.Response(200, text="1"))
    client = make_client(server)
    assert await client.is_working_day(MONDAY) == (True, True)
    assert await client.is_working_day(MONDAY) == (False, False)
