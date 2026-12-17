"""Фоновая задача: отмена броней, которые не подтвердили вовремя."""

import asyncio
import logging
from collections.abc import Awaitable, Callable

from sqlalchemy.exc import SQLAlchemyError

logger = logging.getLogger(__name__)


async def run_expiration(
    cancel_expired: Callable[[], Awaitable[int]], interval_seconds: float
) -> None:
    while True:
        try:
            count = await cancel_expired()
            if count:
                logger.info("Отменено просроченных броней: %s", count)
        except (SQLAlchemyError, OSError):
            # База временно недоступна: задача живёт дальше и попробует ещё раз
            logger.exception("Не удалось отменить просроченные брони")
        await asyncio.sleep(interval_seconds)
