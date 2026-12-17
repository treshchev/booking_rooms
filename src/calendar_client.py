"""Клиент производственного календаря (контракт isdayoff.ru)."""

import asyncio
import logging
import random
from datetime import date

import httpx

logger = logging.getLogger(__name__)


class CalendarClient:
    def __init__(self, http: httpx.AsyncClient, attempts: int, retry_delay_seconds: float) -> None:
        self._http = http
        self._attempts = attempts
        self._retry_delay = retry_delay_seconds
        self._cache: dict[date, bool] = {}
        self._loading: dict[date, asyncio.Task] = {}

    async def is_working_day(self, day: date) -> tuple[bool, bool]:
        """Возвращает пару: рабочий ли день и приблизительный ли это ответ."""
        if day in self._cache:
            return self._cache[day], False

        # Одновременные запросы про один день ждут одну общую загрузку
        if day not in self._loading:
            self._loading[day] = asyncio.create_task(self._load(day))
        # shield: отмена одного запроса не обрывает загрузку для остальных
        return await asyncio.shield(self._loading[day])

    async def _load(self, day: date) -> tuple[bool, bool]:
        try:
            answer = await self._ask(day)
        finally:
            del self._loading[day]

        if answer not in ("0", "1"):
            # Запасное правило. В кэш не кладём, чтобы потом спросить календарь снова
            logger.warning("Календарь недоступен, день %s определён приблизительно", day)
            return day.weekday() < 5, True

        self._cache[day] = answer == "0"
        return self._cache[day], False

    async def _ask(self, day: date) -> str | None:
        """Текст ответа календаря или None, если получить его не удалось."""
        for attempt in range(self._attempts):
            if attempt > 0:
                # Пауза растёт вдвое, случайная добавка разводит повторы по времени
                delay = self._retry_delay * 2 ** (attempt - 1)
                await asyncio.sleep(delay + random.uniform(0, delay))
            try:
                response = await self._http.get(f"/{day:%Y%m%d}")
            except httpx.TransportError:
                continue  # таймаут или обрыв соединения
            if response.status_code >= 500:
                continue
            return response.text.strip() if response.status_code == 200 else None
        return None
