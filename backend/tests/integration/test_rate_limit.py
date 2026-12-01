"""Rate limiting (slowapi, default 60/minute, keyed by JWT 'sub' or client IP).

Production counters live in Redis (RATE_LIMIT_STORAGE_URL, default REDIS_URL) so the limit holds across
workers; the test suite uses memory:// (see conftest). Shared-counter tests run when TEST_REDIS_URL is set.
"""
from __future__ import annotations

import os

import pytest

from app.core.security import create_access_token

pytestmark = pytest.mark.anyio

LIMIT = 60


async def _hammer(client, n, url="/health", headers=None):
    codes = []
    for _ in range(n):
        codes.append((await client.get(url, headers=headers or {})).status_code)
    return codes


async def test_anonymous_requests_are_limited_to_60_per_minute(client):
    codes = await _hammer(client, LIMIT + 1)
    assert codes[:LIMIT] == [200] * LIMIT
    assert codes[LIMIT] == 429


async def test_429_body(client):
    await _hammer(client, LIMIT)
    res = await client.get("/health")
    assert res.status_code == 429
    assert res.json() == {"detail": "Rate limit exceeded: 60 per 1 minute"}
    assert res.headers["retry-after"] == "60"


async def test_authenticated_users_have_separate_buckets(client, factory):
    t = await factory.tenant()
    u1 = await factory.user(t)
    u2 = await factory.user(t)
    h1 = {"Authorization": f"Bearer {create_access_token(u1)[0]}"}
    h2 = {"Authorization": f"Bearer {create_access_token(u2)[0]}"}
    codes1 = await _hammer(client, LIMIT + 1, headers=h1)
    assert codes1[LIMIT] == 429
    # Same client IP, different user: not limited.
    assert (await client.get("/health", headers=h2)).status_code == 200
    # Anonymous traffic from the same IP is a third bucket.
    assert (await client.get("/health")).status_code == 200


async def test_invalid_token_falls_back_to_ip_bucket(client):
    await _hammer(client, LIMIT)
    res = await client.get("/health", headers={"Authorization": "Bearer garbage"})
    assert res.status_code == 429


async def test_login_is_rate_limited(client):
    # Regression guard: with fastapi 0.165 (unpinned latest) include_router no longer flattens routes, slowapi's
    # middleware cannot resolve the handler, and every /api/v1 route is silently exempt. 0.115.x is limited.
    codes = []
    for _ in range(LIMIT + 1):
        res = await client.post("/api/v1/auth/login", json={"email": "nobody@example.com", "password": "wrong"})
        codes.append(res.status_code)
    assert set(codes[:LIMIT]) == {401}
    assert codes[LIMIT] == 429


async def test_limit_counter_is_per_route(client):
    # Documents current behaviour (key_style='url'): exhausting one URL does not limit another.
    await _hammer(client, LIMIT + 1, url="/health")
    res = await client.post("/api/v1/auth/login", json={"email": "nobody@example.com", "password": "wrong"})
    assert res.status_code == 401


async def test_webhooks_are_not_capped_by_the_default_user_limit(client, test_db, monkeypatch):
    import uuid

    import app.api.v1.routers.webhooks as webhooks

    monkeypatch.setattr(webhooks, "create_engine_from_settings", lambda *_a, **_k: test_db.bind)

    url = f"/api/v1/webhooks/aircall/{uuid.uuid4()}"
    codes = []
    for _ in range(LIMIT + 1):
        codes.append((await client.post(url, content=b"{}", headers={"Content-Type": "application/json"})).status_code)
    # Unknown connector -> 404 every time; it must never become 429.
    assert 429 not in codes


# --- storage --------------------------------------------------------------


def _app_with_storage(monkeypatch, storage_url):
    import app.main as main
    from app.core.config import get_settings

    settings = get_settings().model_copy(update={"RATE_LIMIT_STORAGE_URL": storage_url})
    monkeypatch.setattr(main, "get_settings", lambda: settings)
    return main.create_app()


def test_limiter_defaults_to_redis_storage(monkeypatch):
    from limits.storage import RedisStorage

    app = _app_with_storage(monkeypatch, None)
    assert isinstance(app.state.limiter._storage, RedisStorage)


async def test_unreachable_redis_falls_back_to_in_process_limit(monkeypatch):
    import httpx

    app = _app_with_storage(monkeypatch, "redis://127.0.0.1:1/0")
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as c:
        codes = await _hammer(c, LIMIT + 1)
    assert codes[:LIMIT] == [200] * LIMIT
    assert codes[LIMIT] == 429


@pytest.mark.skipif(not os.environ.get("TEST_REDIS_URL"), reason="TEST_REDIS_URL not set")
async def test_workers_share_one_counter_in_redis(monkeypatch):
    """Two app instances (= two workers) on the same Redis share the 60/minute budget."""
    import httpx
    import redis as redis_sync

    url = os.environ["TEST_REDIS_URL"]
    redis_sync.Redis.from_url(url).flushdb()
    worker_a = _app_with_storage(monkeypatch, url)
    worker_b = _app_with_storage(monkeypatch, url)
    try:
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=worker_a), base_url="http://test") as a, \
                httpx.AsyncClient(transport=httpx.ASGITransport(app=worker_b), base_url="http://test") as b:
            codes = await _hammer(a, LIMIT // 2) + await _hammer(b, LIMIT // 2)
            assert codes == [200] * LIMIT
            assert (await a.get("/health")).status_code == 429
            assert (await b.get("/health")).status_code == 429
    finally:
        redis_sync.Redis.from_url(url).flushdb()
