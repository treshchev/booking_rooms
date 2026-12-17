"""Настройки сервиса. Читаются из переменных окружения или файла .env."""

from functools import lru_cache
from zoneinfo import ZoneInfo

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str
    jwt_secret: str = Field(min_length=32)
    jwt_lifetime_minutes: int = 60

    calendar_base_url: str
    calendar_connect_timeout_seconds: float = 1.0
    calendar_read_timeout_seconds: float = 2.0
    calendar_attempts: int = 3
    calendar_retry_delay_seconds: float = 0.2

    # В этом часовом поясе определяются сутки и рабочий день
    company_timezone: ZoneInfo = ZoneInfo("Europe/Moscow")

    pending_lifetime_minutes: int = 15
    expiration_check_seconds: float = 30.0


@lru_cache
def get_settings() -> Settings:
    return Settings()
