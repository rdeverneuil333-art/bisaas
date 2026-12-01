"""Shared engine / Redis client (app.db.session): no new pool per request."""
from __future__ import annotations

import asyncio
import os


os.environ.setdefault("DATABASE_URL", "sqlite+aiosqlite:///:memory:")
os.environ.setdefault("REDIS_URL", "redis://localhost:6379/0")

from app.db import session as db_session  # noqa: E402


class _Settings:
    def __init__(self, url="sqlite+aiosqlite:///:memory:", redis_url="redis://localhost:6379/0"):
        self.DATABASE_URL = url
        self.REDIS_URL = redis_url


async def test_engine_is_reused_within_a_loop():
    s = _Settings()
    first = db_session.create_engine_from_settings(s)
    assert db_session.create_engine_from_settings(s) is first
    other = db_session.create_engine_from_settings(_Settings("sqlite+aiosqlite:///other.db"))
    assert other is not first


async def test_get_session_reuses_the_shared_engine(monkeypatch):
    monkeypatch.setattr(db_session, "get_settings", lambda: _Settings())
    shared = db_session.create_engine_from_settings()
    binds = []
    for _ in range(3):
        gen = db_session.get_session()
        sess = await gen.__anext__()
        binds.append(sess.bind)
        await gen.aclose()
    assert all(b is shared for b in binds)


async def test_get_redis_reuses_one_client(monkeypatch):
    monkeypatch.setattr(db_session, "get_settings", lambda: _Settings())
    assert await db_session.get_redis() is await db_session.get_redis()


async def test_create_redis_from_settings_returns_a_caller_owned_client():
    s = _Settings()
    a = await db_session.create_redis_from_settings(s)
    b = await db_session.create_redis_from_settings(s)
    assert a is not b
    await a.close()
    await b.close()


def test_engines_are_per_event_loop():
    s = _Settings()

    async def grab():
        return db_session.create_engine_from_settings(s)

    loop1, loop2 = asyncio.new_event_loop(), asyncio.new_event_loop()
    try:
        assert loop1.run_until_complete(grab()) is not loop2.run_until_complete(grab())
    finally:
        loop1.close()
        loop2.close()


async def test_dispose_all_clears_the_current_loop(monkeypatch):
    s = _Settings()
    monkeypatch.setattr(db_session, "get_settings", lambda: s)
    first = db_session.create_engine_from_settings(s)
    await db_session.get_redis()
    await db_session.dispose_all()
    assert db_session.create_engine_from_settings(s) is not first
