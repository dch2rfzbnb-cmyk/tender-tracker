"""Конфигурация приложения.

Все настройки читаются из окружения — двенадцатифакторный подход. В коде
нет ни одного значения, которое нельзя переопределить при деплое, и ни
одного секрета в репозитории (см. .env.example).
"""

from __future__ import annotations

from functools import lru_cache

from pydantic import Field, PostgresDsn, RedisDsn
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "tender-tracker"
    environment: str = Field(default="local", pattern="^(local|ci|staging|production)$")
    debug: bool = False

    # --- база данных -------------------------------------------------
    database_url: PostgresDsn = Field(
        default=PostgresDsn("postgresql+asyncpg://tender:tender@localhost:5432/tender"),
        description="DSN для asyncpg-драйвера SQLAlchemy",
    )
    db_pool_size: int = 10
    db_max_overflow: int = 20
    db_echo: bool = False

    # --- кэш ---------------------------------------------------------
    redis_url: RedisDsn = Field(default=RedisDsn("redis://localhost:6379/0"))
    analytics_cache_ttl: int = Field(
        default=60,
        description="TTL кэша аналитики, сек. Аналитика тяжёлая и не обязана "
        "быть строго актуальной — секундный лаг здесь допустим.",
    )

    # --- API ---------------------------------------------------------
    api_prefix: str = "/api/v1"
    default_page_size: int = 20
    max_page_size: int = 100

    @property
    def sync_database_url(self) -> str:
        """DSN для инструментов без поддержки async (Alembic, psql-скрипты)."""
        return str(self.database_url).replace("+asyncpg", "+psycopg")


@lru_cache
def get_settings() -> Settings:
    """Кэшируем: настройки читаются один раз за жизнь процесса."""
    return Settings()
