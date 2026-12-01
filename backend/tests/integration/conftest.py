from __future__ import annotations

import os
import uuid

import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.hazmat.primitives import serialization
from cryptography.fernet import Fernet
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
import fakeredis.aioredis
import httpx


def _generate_rsa_pem() -> tuple[str, str]:
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    private_pem = key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    ).decode("utf-8")
    public_pem = key.public_key().public_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PublicFormat.SubjectPublicKeyInfo,
    ).decode("utf-8")
    return private_pem, public_pem


# Ensure required settings exist before importing app.main.
private_pem, public_pem = _generate_rsa_pem()
os.environ.setdefault("DATABASE_URL", "sqlite+aiosqlite:///:memory:")
os.environ.setdefault("REDIS_URL", "redis://localhost:6379/0")
# Per-process rate-limit counters in tests (production default is REDIS_URL).
os.environ.setdefault("RATE_LIMIT_STORAGE_URL", "memory://")
os.environ.setdefault("JWT_PRIVATE_KEY", private_pem)
os.environ.setdefault("JWT_PUBLIC_KEY", public_pem)
os.environ.setdefault("ENCRYPTION_KEY", Fernet.generate_key().decode("utf-8"))

# OAuth config for endpoint registration.
os.environ.setdefault("GOOGLE_CLIENT_ID", "test-google-id")
os.environ.setdefault("GOOGLE_CLIENT_SECRET", "test-google-secret")
os.environ.setdefault("MICROSOFT_CLIENT_ID", "test-ms-id")
os.environ.setdefault("MICROSOFT_CLIENT_SECRET", "test-ms-secret")


from app.main import app as fastapi_app  # noqa: E402
from app.db.models import Base, Interaction, Connector, Queue, Tenant, User
from app.core.config import get_settings  # noqa: E402
from app.core.security import hash_password  # noqa: E402
from app.db.session import get_session as get_session_dep, get_redis as get_redis_dep  # noqa: E402


@pytest.fixture(scope="function")
async def test_db() -> AsyncSession:
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    async_session = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)
    async with async_session() as session:
        yield session


@pytest.fixture(autouse=True)
def _reset_rate_limiter():
    # The slowapi limiter uses in-memory storage on the module-level app, so counts
    # would otherwise leak between tests and trip the 60/minute default limit.
    fastapi_app.state.limiter.reset()
    yield
    fastapi_app.state.limiter.reset()


@pytest.fixture(scope="function")
def fake_redis():
    return fakeredis.aioredis.FakeRedis()


@pytest.fixture(scope="function")
async def client(test_db, fake_redis):
    # Override deps for this test.
    async def override_get_session():
        yield test_db

    async def override_get_redis():
        return fake_redis

    fastapi_app.dependency_overrides[get_session_dep] = override_get_session
    fastapi_app.dependency_overrides[get_redis_dep] = override_get_redis

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=fastapi_app),
        base_url="http://test",
    ) as ac:
        yield ac

    fastapi_app.dependency_overrides.clear()


@pytest.fixture(scope="function")
async def seeded_tenant(test_db):
    tenant_id = uuid.uuid4()
    connector_id = uuid.uuid4()
    queue_external_id = "queue-1"

    test_db.add(Tenant(tenant_id=tenant_id, name="Tenant A", slug="tenant-a", plan_tier="starter", is_active=True, settings={}))
    test_db.add(
        Connector(
            connector_id=connector_id,
            tenant_id=tenant_id,
            platform="aircall",
            display_name="Aircall",
            credentials={},
            webhook_secret=None,
            is_active=True,
            last_sync_at=None,
            sync_status=None,
            settings={},
        )
    )
    test_db.add(
        Queue(
            tenant_id=tenant_id,
            connector_id=connector_id,
            external_id=queue_external_id,
            queue_id=queue_external_id,
            name="Support",
            channel="voice",
            sla_target_seconds=20,
            sla_target_percent=80.0,
        )
    )

    base = __import__("datetime").datetime(2026, 3, 23, tzinfo=__import__("datetime").timezone.utc)

    interactions = [
        Interaction(
            tenant_id=tenant_id,
            connector_id=connector_id,
            external_id="call-1",
            platform="aircall",
            direction="inbound",
            channel="voice",
            agent_id="agent-1",
            agent_name="Agent 1",
            queue_id=queue_external_id,
            queue_name="Support",
            started_at=base.replace(hour=0, minute=10),
            answered_at=base.replace(hour=0, minute=12),
            ended_at=base.replace(hour=0, minute=40),
            duration_seconds=100,
            talk_time_seconds=90,
            hold_time_seconds=0,
            queue_time_seconds=10,
            wrap_time_seconds=0,
            ring_time_seconds=0,
            transfer_count=0,
            transferred=False,
            abandoned=False,
            voicemail=False,
            recording_url=None,
            tags=["tag-a"],
            csat_score=5.0,
            nps_score=10,
            resolution_status=None,
            fcr=True,
            repeat_contact=False,
            raw_payload={},
        ),
        Interaction(
            tenant_id=tenant_id,
            connector_id=connector_id,
            external_id="call-2",
            platform="aircall",
            direction="inbound",
            channel="voice",
            agent_id="agent-1",
            agent_name="Agent 1",
            queue_id=queue_external_id,
            queue_name="Support",
            started_at=base.replace(hour=0, minute=40),
            answered_at=base.replace(hour=0, minute=45),
            ended_at=base.replace(hour=0, minute=55),
            duration_seconds=200,
            talk_time_seconds=180,
            hold_time_seconds=0,
            queue_time_seconds=30,
            wrap_time_seconds=0,
            ring_time_seconds=0,
            transfer_count=0,
            transferred=False,
            abandoned=False,
            voicemail=False,
            recording_url=None,
            tags=[],
            csat_score=4.0,
            nps_score=4,
            resolution_status=None,
            fcr=False,
            repeat_contact=False,
            raw_payload={},
        ),
        Interaction(
            tenant_id=tenant_id,
            connector_id=connector_id,
            external_id="call-3",
            platform="aircall",
            direction="inbound",
            channel="voice",
            agent_id="agent-2",
            agent_name="Agent 2",
            queue_id=queue_external_id,
            queue_name="Support",
            started_at=base.replace(hour=1, minute=5),
            answered_at=base.replace(hour=1, minute=7),
            ended_at=base.replace(hour=1, minute=30),
            duration_seconds=500,
            talk_time_seconds=450,
            hold_time_seconds=0,
            queue_time_seconds=5,
            wrap_time_seconds=0,
            ring_time_seconds=0,
            transfer_count=0,
            transferred=False,
            abandoned=True,
            voicemail=False,
            recording_url=None,
            tags=[],
            csat_score=None,
            nps_score=9,
            resolution_status=None,
            fcr=False,
            repeat_contact=False,
            raw_payload={},
        ),
        Interaction(
            tenant_id=tenant_id,
            connector_id=connector_id,
            external_id="call-4",
            platform="aircall",
            direction="inbound",
            channel="voice",
            agent_id="agent-1",
            agent_name="Agent 1",
            queue_id=queue_external_id,
            queue_name="Support",
            started_at=base.replace(hour=1, minute=20),
            answered_at=base.replace(hour=1, minute=22),
            ended_at=base.replace(hour=1, minute=40),
            duration_seconds=300,
            talk_time_seconds=270,
            hold_time_seconds=0,
            queue_time_seconds=20,
            wrap_time_seconds=0,
            ring_time_seconds=0,
            transfer_count=0,
            transferred=False,
            abandoned=False,
            voicemail=False,
            recording_url=None,
            tags=[],
            csat_score=None,
            nps_score=7,
            resolution_status=None,
            fcr=False,
            repeat_contact=False,
            raw_payload={},
        ),
        Interaction(
            tenant_id=tenant_id,
            connector_id=connector_id,
            external_id="call-5",
            platform="aircall",
            direction="inbound",
            channel="voice",
            agent_id="agent-3",
            agent_name="Agent 3",
            queue_id=queue_external_id,
            queue_name="Support",
            started_at=base.replace(hour=2, minute=1),
            answered_at=None,
            ended_at=base.replace(hour=2, minute=5),
            duration_seconds=400,
            talk_time_seconds=360,
            hold_time_seconds=0,
            queue_time_seconds=None,
            wrap_time_seconds=0,
            ring_time_seconds=0,
            transfer_count=0,
            transferred=False,
            abandoned=False,
            voicemail=False,
            recording_url=None,
            tags=[],
            csat_score=None,
            nps_score=6,
            resolution_status=None,
            fcr=True,
            repeat_contact=False,
            raw_payload={},
        ),
    ]
    test_db.add_all(interactions)

    analyst_user = User(
        user_id=uuid.uuid4(),
        tenant_id=tenant_id,
        email="analyst@example.com",
        hashed_password=hash_password("TestPassword123!"),
        full_name="Analyst",
        role="analyst",
        is_active=True,
    )
    viewer_user = User(
        user_id=uuid.uuid4(),
        tenant_id=tenant_id,
        email="viewer@example.com",
        hashed_password=hash_password("TestPassword123!"),
        full_name="Viewer",
        role="viewer",
        is_active=True,
    )
    test_db.add_all([analyst_user, viewer_user])
    await test_db.commit()
    return {
        "tenant_id": tenant_id,
        "analyst_email": analyst_user.email,
        "viewer_email": viewer_user.email,
        "connector_id": connector_id,
        "queue_external_id": queue_external_id,
    }



# ---------------------------------------------------------------------------
# Generic data factory used by the isolation / webhook / export / admin tests.
# ---------------------------------------------------------------------------

TEST_PASSWORD = "TestPassword123!"


class DataFactory:
    """Small helper that inserts rows into the test DB and logs users in."""

    def __init__(self, session: AsyncSession, client: httpx.AsyncClient | None = None):
        self.session = session
        self.client = client
        self._seq = 0

    def _next(self) -> int:
        self._seq += 1
        return self._seq

    async def tenant(self, name: str | None = None, **kw) -> Tenant:
        n = self._next()
        t = Tenant(
            tenant_id=uuid.uuid4(),
            name=name or f"Tenant {n}",
            slug=f"tenant-{uuid.uuid4().hex[:8]}",
            plan_tier="starter",
            is_active=True,
            settings={},
            **kw,
        )
        self.session.add(t)
        await self.session.commit()
        return t

    async def connector(self, tenant: Tenant, platform: str = "aircall", **kw) -> Connector:
        c = Connector(
            connector_id=uuid.uuid4(),
            tenant_id=tenant.tenant_id,
            platform=platform,
            display_name=platform,
            credentials=kw.pop("credentials", {}),
            webhook_secret=kw.pop("webhook_secret", None),
            is_active=kw.pop("is_active", True),
            settings={},
            **kw,
        )
        self.session.add(c)
        await self.session.commit()
        return c

    async def user(self, tenant: Tenant, role: str = "analyst", bu_ids=None, **kw) -> User:
        n = self._next()
        u = User(
            user_id=uuid.uuid4(),
            tenant_id=tenant.tenant_id,
            email=kw.pop("email", f"user{n}-{uuid.uuid4().hex[:6]}@example.com"),
            hashed_password=hash_password(TEST_PASSWORD),
            full_name=kw.pop("full_name", f"User {n}"),
            role=role,
            is_active=kw.pop("is_active", True),
            bu_ids=[str(b) for b in (bu_ids or [])],
            **kw,
        )
        self.session.add(u)
        await self.session.commit()
        return u

    async def bu(self, tenant: Tenant, name: str, parent=None, is_active: bool = True):
        from app.db.models import BusinessUnit

        b = BusinessUnit(
            bu_id=uuid.uuid4(),
            tenant_id=tenant.tenant_id,
            name=name,
            parent_bu_id=parent.bu_id if parent is not None else None,
            is_active=is_active,
        )
        self.session.add(b)
        await self.session.commit()
        return b

    async def agent(self, tenant: Tenant, connector: Connector, external_id: str, bu=None, name=None):
        from app.db.models import Agent

        a = Agent(
            tenant_id=tenant.tenant_id,
            connector_id=connector.connector_id,
            external_id=external_id,
            agent_id=external_id,
            bu_id=bu.bu_id if bu is not None else None,
            name=name or external_id,
            is_active=True,
            skills={},
        )
        self.session.add(a)
        await self.session.commit()
        return a

    async def queue(self, tenant: Tenant, connector: Connector, external_id: str, bu=None, name=None):
        q = Queue(
            tenant_id=tenant.tenant_id,
            connector_id=connector.connector_id,
            external_id=external_id,
            queue_id=external_id,
            bu_id=bu.bu_id if bu is not None else None,
            name=name or external_id,
            channel="voice",
            sla_target_seconds=20,
            sla_target_percent=80.0,
        )
        self.session.add(q)
        await self.session.commit()
        return q

    async def interaction(self, tenant: Tenant, connector: Connector, **kw) -> Interaction:
        import datetime as _dt

        n = self._next()
        started = kw.pop("started_at", _dt.datetime(2026, 3, 23, 10, 0, tzinfo=_dt.timezone.utc))
        defaults = dict(
            interaction_id=uuid.uuid4(),
            tenant_id=tenant.tenant_id,
            connector_id=connector.connector_id,
            external_id=f"ext-{n}-{uuid.uuid4().hex[:6]}",
            platform=connector.platform,
            direction="inbound",
            channel="voice",
            agent_id=None,
            agent_name=None,
            queue_id=None,
            queue_name=None,
            started_at=started,
            answered_at=started + _dt.timedelta(seconds=10),
            ended_at=started + _dt.timedelta(minutes=5),
            duration_seconds=300,
            talk_time_seconds=280,
            hold_time_seconds=0,
            queue_time_seconds=10,
            wrap_time_seconds=0,
            ring_time_seconds=0,
            transfer_count=0,
            transferred=False,
            abandoned=False,
            voicemail=False,
            tags=[],
            csat_score=4.0,
            nps_score=9,
            fcr=True,
            repeat_contact=False,
            raw_payload={},
        )
        defaults.update(kw)
        i = Interaction(**defaults)
        self.session.add(i)
        await self.session.commit()
        return i

    async def token(self, user: User) -> str:
        assert self.client is not None, "factory was built without a client"
        res = await self.client.post("/api/v1/auth/login", json={"email": user.email, "password": TEST_PASSWORD})
        assert res.status_code == 200, res.text
        return res.json()["access_token"]

    async def auth(self, user: User) -> dict:
        return {"Authorization": f"Bearer {await self.token(user)}"}


@pytest.fixture(scope="function")
async def factory(test_db, client) -> DataFactory:
    return DataFactory(test_db, client)
