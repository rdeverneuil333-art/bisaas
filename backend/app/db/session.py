from __future__ import annotations

from typing import AsyncIterator

from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, create_async_engine
from sqlalchemy.orm import sessionmaker

from app.core.config import get_settings


def create_engine_from_settings(settings=None) -> AsyncEngine:
    settings = settings or get_settings()
    # Expect a SQLAlchemy async driver in DATABASE_URL, e.g. postgresql+asyncpg://...
    return create_async_engine(settings.DATABASE_URL, pool_pre_ping=True)


def create_session_factory(engine: AsyncEngine) -> sessionmaker[AsyncSession]:
    return sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)


async def create_redis_from_settings(settings=None) -> Redis:
    settings = settings or get_settings()
    # redis-py accepts a redis URL.
    client: Redis = Redis.from_url(settings.REDIS_URL)
    return client


async def get_redis() -> Redis:
    settings = get_settings()
    redis = Redis.from_url(settings.REDIS_URL)
    return redis


async def get_engine() -> AsyncEngine:
    return create_engine_from_settings()


async def get_session() -> AsyncIterator[AsyncSession]:
    settings = get_settings()
    engine = create_engine_from_settings(settings)
    factory = create_session_factory(engine)
    async with factory() as session:
        yield session

