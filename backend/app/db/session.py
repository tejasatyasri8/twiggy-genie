from __future__ import annotations

from collections.abc import AsyncGenerator
from typing import Any

from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase

from app.core.config import normalize_async_database_url, settings


class Base(DeclarativeBase):
    """Declarative base shared by all ORM models."""


def get_connect_args(pool_mode: str | None = None) -> dict[str, Any]:
    """Return asyncpg connect_args. Disables statement cache in pooled mode (Neon/Supavisor)."""
    mode = (pool_mode or settings.db_pool_mode).strip().lower()
    if mode == "pooled":
        return {"statement_cache_size": 0}
    return {}


def build_engine(
    database_url: str | None = None,
    pool_mode: str | None = None,
) -> AsyncEngine:
    url = normalize_async_database_url(database_url or settings.database_url)
    return create_async_engine(
        url,
        pool_pre_ping=True,
        connect_args=get_connect_args(pool_mode),
    )


engine: AsyncEngine = build_engine()

AsyncSessionLocal: async_sessionmaker[AsyncSession] = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
)


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """FastAPI dependency yielding an async SQLAlchemy session."""
    async with AsyncSessionLocal() as session:
        yield session
