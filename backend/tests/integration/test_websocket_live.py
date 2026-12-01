"""WebSocket live updates (/api/v1/ws/live) and the live snapshot recompute."""
from __future__ import annotations

import json
import time
import uuid
from datetime import datetime, timedelta, timezone

import fakeredis
import fakeredis.aioredis
import pytest
from jose import jwt
from starlette.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from app.core.config import get_settings
from app.core.security import _normalize_pem_key, create_access_token, create_refresh_token
from app.db.models import User
from app.main import app as fastapi_app

WS_URL = "/api/v1/ws/live"


@pytest.fixture
def redis_server(monkeypatch):
    """One fake Redis server shared by the app (async client) and the test (sync client)."""
    import app.api.v1.ws.ws as ws_module

    server = fakeredis.FakeServer()

    async def fake_create_redis(*_a, **_k):
        return fakeredis.aioredis.FakeRedis(server=server)

    monkeypatch.setattr(ws_module, "create_redis_from_settings", fake_create_redis)
    return server


@pytest.fixture
def sync_redis(redis_server):
    return fakeredis.FakeRedis(server=redis_server)


# Users the WebSocket's DB lookup should find (see ws_client). Reset per test.
_DB_USERS: list[User] = []


@pytest.fixture
def ws_client(redis_server):
    from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
    from sqlalchemy.pool import StaticPool

    from app.db.models import Base
    from app.db.session import get_session as get_session_dep

    _DB_USERS.clear()

    async def override_get_session():
        # Built inside the app's event loop (TestClient runs it in its own thread).
        engine = create_async_engine("sqlite+aiosqlite:///:memory:", poolclass=StaticPool)
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        factory = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)
        async with factory() as session:
            for u in _DB_USERS:
                session.add(
                    User(user_id=u.user_id, tenant_id=u.tenant_id, email=u.email, role=u.role,
                         hashed_password="x", is_active=True)
                )
            await session.commit()
            yield session
        await engine.dispose()

    fastapi_app.dependency_overrides[get_session_dep] = override_get_session
    # Not used as a context manager on purpose: that would run the startup hook and start APScheduler.
    yield TestClient(fastapi_app)
    fastapi_app.dependency_overrides.pop(get_session_dep, None)
    _DB_USERS.clear()


def _user(tenant_id=None, role="analyst", *, in_db=True) -> User:
    user = User(
        user_id=uuid.uuid4(), tenant_id=tenant_id or uuid.uuid4(), email=f"ws-{uuid.uuid4().hex[:8]}@example.com", role=role
    )
    if in_db:
        _DB_USERS.append(user)
    return user


def _access_token(user: User) -> str:
    return create_access_token(user)[0]


def _wait_for_subscriber(sync_redis, channel: str, timeout: float = 3.0) -> None:
    deadline = time.time() + timeout
    while time.time() < deadline:
        counts = dict(sync_redis.pubsub_numsub(channel))
        if counts.get(channel.encode(), 0) >= 1:
            return
        time.sleep(0.02)
    raise AssertionError(f"no subscriber on {channel}")


def _channel(tenant_id) -> str:
    return f"tenant:{tenant_id}:live"


def test_missing_token_is_closed_with_policy_violation(ws_client):
    with ws_client.websocket_connect(WS_URL) as ws:
        with pytest.raises(WebSocketDisconnect) as exc:
            ws.receive_json()
    assert exc.value.code == 1008


def test_invalid_token_is_closed_with_policy_violation(ws_client):
    with ws_client.websocket_connect(f"{WS_URL}?token=not-a-jwt") as ws:
        with pytest.raises(WebSocketDisconnect) as exc:
            ws.receive_json()
    assert exc.value.code == 1008


def test_token_signed_with_other_key_is_rejected(ws_client):
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import rsa

    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    pem = key.private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
    ).decode()
    token = jwt.encode({"sub": str(uuid.uuid4()), "tenant_id": str(uuid.uuid4())}, pem, algorithm="RS256")
    with ws_client.websocket_connect(f"{WS_URL}?token={token}") as ws:
        with pytest.raises(WebSocketDisconnect) as exc:
            ws.receive_json()
    assert exc.value.code == 1008


def test_expired_token_is_rejected(ws_client):
    settings = get_settings()
    token = jwt.encode(
        {
            "sub": str(uuid.uuid4()),
            "tenant_id": str(uuid.uuid4()),
            "type": "access",
            "exp": int((datetime.now(timezone.utc) - timedelta(minutes=1)).timestamp()),
        },
        _normalize_pem_key(settings.JWT_PRIVATE_KEY),
        algorithm="RS256",
    )
    with ws_client.websocket_connect(f"{WS_URL}?token={token}") as ws:
        with pytest.raises(WebSocketDisconnect) as exc:
            ws.receive_json()
    assert exc.value.code == 1008


def test_initial_message_is_empty_snapshot_when_none_cached(ws_client):
    with ws_client.websocket_connect(f"{WS_URL}?token={_access_token(_user())}") as ws:
        msg = ws.receive_json()
    assert msg["type"] == "snapshot"
    assert set(msg["payload"]) == {"kpis", "queues", "feed"}
    assert msg["payload"]["kpis"]["total_today"] == 0
    assert "timestamp" in msg


def test_initial_snapshot_is_the_callers_tenant_only(ws_client, sync_redis):
    me, other = _user(), _user()
    sync_redis.set(f"tenant:{me.tenant_id}:live:snapshot", json.dumps({"kpis": {"total_today": 5}, "queues": [], "feed": []}))
    sync_redis.set(f"tenant:{other.tenant_id}:live:snapshot", json.dumps({"kpis": {"total_today": 99}, "queues": [], "feed": []}))
    with ws_client.websocket_connect(f"{WS_URL}?token={_access_token(me)}") as ws:
        msg = ws.receive_json()
    assert msg["payload"]["kpis"]["total_today"] == 5


def test_legacy_flat_snapshot_is_normalised(ws_client, sync_redis):
    me = _user()
    sync_redis.set(
        f"tenant:{me.tenant_id}:live:snapshot",
        json.dumps({"total_interactions": 12, "abandon_rate": 0.25, "avg_handle_time": 200, "service_level": 0.8}),
    )
    with ws_client.websocket_connect(f"{WS_URL}?token={_access_token(me)}") as ws:
        payload = ws.receive_json()["payload"]
    assert payload["kpis"] == {
        "total_today": 12.0,
        "active_now": 0,
        "abandon_rate_today": 0.25,
        "avg_handle_time_today": 200.0,
        "sla_today": 0.8,
    }
    assert payload["queues"] == [] and payload["feed"] == []


def test_published_updates_are_forwarded_and_other_tenants_are_not(ws_client, sync_redis):
    me, other = _user(), _user()
    with ws_client.websocket_connect(f"{WS_URL}?token={_access_token(me)}") as ws:
        ws.receive_json()  # snapshot
        _wait_for_subscriber(sync_redis, _channel(me.tenant_id))
        sync_redis.publish(_channel(other.tenant_id), json.dumps({"type": "kpi_update", "payload": {"leak": True}}))
        sync_redis.publish(_channel(me.tenant_id), json.dumps({"type": "kpi_update", "payload": {"kpis": {"total_today": 7}}}))
        msg = ws.receive_json()
    assert msg == {"type": "kpi_update", "payload": {"kpis": {"total_today": 7}}}


def test_legacy_data_key_is_renamed_to_payload(ws_client, sync_redis):
    me = _user()
    with ws_client.websocket_connect(f"{WS_URL}?token={_access_token(me)}") as ws:
        ws.receive_json()
        _wait_for_subscriber(sync_redis, _channel(me.tenant_id))
        sync_redis.publish(_channel(me.tenant_id), json.dumps({"type": "new_interaction", "data": {"id": 1}}))
        msg = ws.receive_json()
    assert msg == {"type": "new_interaction", "payload": {"id": 1}}


def test_non_json_message_is_wrapped(ws_client, sync_redis):
    me = _user()
    with ws_client.websocket_connect(f"{WS_URL}?token={_access_token(me)}") as ws:
        ws.receive_json()
        _wait_for_subscriber(sync_redis, _channel(me.tenant_id))
        sync_redis.publish(_channel(me.tenant_id), "plain text")
        msg = ws.receive_json()
    assert msg["type"] == "kpi_update"
    assert msg["payload"] == {"raw": "plain text"}


def test_refresh_token_is_rejected_on_websocket(ws_client):
    token = create_refresh_token(_user())[0]
    with ws_client.websocket_connect(f"{WS_URL}?token={token}") as ws:
        with pytest.raises(WebSocketDisconnect) as exc:
            ws.receive_json()
    assert exc.value.code == 1008


def test_unknown_user_is_rejected_on_websocket(ws_client):
    with ws_client.websocket_connect(f"{WS_URL}?token={_access_token(_user(in_db=False))}") as ws:
        with pytest.raises(WebSocketDisconnect) as exc:
            ws.receive_json()
    assert exc.value.code == 1008


# ---------------------------------------------------------------------------
# Live snapshot recompute (what webhooks trigger)
# ---------------------------------------------------------------------------


@pytest.fixture
def recompute_env(monkeypatch, test_db):
    import app.services.webhook_recompute as wr

    server = fakeredis.FakeServer()
    built: list = []

    async def fake_create_redis(*_a, **_k):
        return fakeredis.aioredis.FakeRedis(server=server)

    async def fake_build(_session, tenant_id, date_from, date_to):
        # The real builder uses Postgres-only interval SQL; its content is covered by unit tests.
        built.append((tenant_id, date_from, date_to))
        return {"kpis": {"total_today": 1.0}, "queues": [], "feed": []}

    monkeypatch.setattr(wr, "create_engine_from_settings", lambda *_a, **_k: test_db.bind)
    monkeypatch.setattr(wr, "create_redis_from_settings", fake_create_redis)
    monkeypatch.setattr(wr, "_build_live_snapshot", fake_build)
    return fakeredis.FakeRedis(server=server), built


@pytest.mark.anyio
async def test_recompute_publishes_to_own_tenant_channel_in_order(factory, recompute_env):
    from app.services.webhook_recompute import recompute_tenant_live

    redis, built = recompute_env
    tenant = await factory.tenant()
    other = await factory.tenant()
    pubsub = redis.pubsub()
    pubsub.subscribe(_channel(tenant.tenant_id), _channel(other.tenant_id))
    pubsub.get_message(timeout=1)
    pubsub.get_message(timeout=1)

    await recompute_tenant_live(tenant.tenant_id, new_interaction={"interaction_id": "x-1"})

    assert built[0][0] == tenant.tenant_id
    stored = json.loads(redis.get(f"tenant:{tenant.tenant_id}:live:snapshot"))
    assert stored["kpis"]["total_today"] == 1.0
    assert redis.ttl(f"tenant:{tenant.tenant_id}:live:snapshot") > 0
    assert redis.get(f"tenant:{other.tenant_id}:live:snapshot") is None

    msgs = []
    while (m := pubsub.get_message(timeout=0.5)) is not None:
        msgs.append((m["channel"].decode(), json.loads(m["data"])["type"]))
    assert msgs == [
        (_channel(tenant.tenant_id), "snapshot"),
        (_channel(tenant.tenant_id), "kpi_update"),
        (_channel(tenant.tenant_id), "new_interaction"),
    ]


@pytest.mark.anyio
async def test_recompute_clears_tenant_metric_cache_only(factory, recompute_env, test_db):
    from sqlalchemy import func, select

    from app.db.models import MetricsCache
    from app.services.webhook_recompute import recompute_tenant_live

    tenant = await factory.tenant()
    other = await factory.tenant()
    for t in (tenant, other):
        test_db.add(MetricsCache(tenant_id=t.tenant_id, metric_key="stale", dimensions={"k": str(t.tenant_id)}, value=1.0))
    await test_db.commit()

    await recompute_tenant_live(tenant.tenant_id)

    stale = select(func.count()).select_from(MetricsCache).where(MetricsCache.metric_key == "stale")
    assert await test_db.scalar(stale.where(MetricsCache.tenant_id == tenant.tenant_id)) == 0
    assert await test_db.scalar(stale.where(MetricsCache.tenant_id == other.tenant_id)) == 1
