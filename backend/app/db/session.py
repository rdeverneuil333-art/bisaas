from __future__ import annotations

import asyncio
import weakref
from typing import AsyncIterator, Dict, Optional

from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, create_async_engine
from sqlalchemy.orm import sessionmaker

from app.core.config import get_settings

# One engine (and one Redis client) per database URL per event loop, reused for the life of the
# process. Previously every request, webhook, recompute and scheduler run built a new engine with
# its own connection pool and never disposed it, so connections piled up under load.
# Keyed by event loop because asyncpg/redis connections are bound to the loop that opened them
# (one loop per worker in production; tests run several).
_engines: "weakref.WeakKeyDictionary[asyncio.AbstractEventLoop, Dict[str, AsyncEngine]]" = weakref.WeakKeyDictionary()
_redis_clients: "weakref.WeakKeyDictionary[asyncio.AbstractEventLoop, Dict[str, Redis]]" = weakref.WeakKeyDictionary()


def _current_loop() -> Optional[asyncio.AbstractEventLoop]:
    try:
        return asyncio.get_running_loop()
    except RuntimeError:
        return None


def _new_engine(url: str) -> AsyncEngine:
    # Expect a SQLAlchemy async driver in DATABASE_URL, e.g. postgresql+asyncpg://...
    return create_async_engine(url, pool_pre_ping=True)


def create_engine_from_settings(settings=None) -> AsyncEngine:
    """Shared engine for the current event loop. Callers must not dispose it."""
    settings = settings or get_settings()
    url = settings.DATABASE_URL
    loop = _current_loop()
    if loop is None:
        return _new_engine(url)
    per_loop = _engines.setdefault(loop, {})
    engine = per_loop.get(url)
    if engine is None:
        engine = per_loop[url] = _new_engine(url)
    return engine


def create_session_factory(engine: AsyncEngine) -> sessionmaker[AsyncSession]:
    return sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)


async def create_redis_from_settings(settings=None) -> Redis:
    """A new Redis client the caller owns and must close (used for pub/sub connections)."""
    settings = settings or get_settings()
    client: Redis = Redis.from_url(settings.REDIS_URL)
    return client


async def get_redis() -> Redis:
    """Shared Redis client for request handlers. Callers must not close it."""
    settings = get_settings()
    url = settings.REDIS_URL
    loop = _current_loop()
    per_loop = _redis_clients.setdefault(loop, {}) if loop is not None else {}
    client = per_loop.get(url)
    if client is None:
        client = per_loop[url] = Redis.from_url(url)
    return client


async def get_engine() -> AsyncEngine:
    return create_engine_from_settings()


async def get_session() -> AsyncIterator[AsyncSession]:
    factory = create_session_factory(create_engine_from_settings())
    async with factory() as session:
        yield session


async def dispose_all() -> None:
    """Close the current loop's shared engines and Redis clients (app shutdown)."""
    loop = _current_loop()
    if loop is None:
        return
    for engine in _engines.pop(loop, {}).values():
        await engine.dispose()
    for client in _redis_clients.pop(loop, {}).values():
        await client.close()
