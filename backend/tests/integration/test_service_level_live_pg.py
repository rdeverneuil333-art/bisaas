"""Live snapshot carries every Service Level calculation (real Postgres).

Runs when TEST_POSTGRES_URL points at a migrated database; skipped otherwise.
Same population as test_service_level_methods: met 3, answered 4, offered 6, short 1.
"""
from __future__ import annotations

import os
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.db.models import Agent, BusinessUnit, Connector, Interaction, MetricsCache, Queue, Tenant, User

PG_URL = os.environ.get("TEST_POSTGRES_URL")
pytestmark = [
    pytest.mark.anyio,
    pytest.mark.skipif(not PG_URL, reason="TEST_POSTGRES_URL not set"),
]

EXPECTED = {"answered": 75.0, "offered": 50.0, "offered_minus_short": 60.0}


@pytest.fixture
async def world():
    from tests.integration.conftest import DataFactory

    engine = create_async_engine(PG_URL)
    factory_ = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)
    async with factory_() as session:
        df = DataFactory(session, None)
        t = await df.tenant()
        t.settings = {"service_level_method": "offered_minus_short", "realtime_sla_seconds": 20}
        session.add(t)
        await session.commit()
        c = await df.connector(t)
        await df.queue(t, c, "q1")
        now = datetime.now(timezone.utc)
        base = now - timedelta(minutes=30)
        for i, q in enumerate((5, 10, 15, 40)):
            s = base + timedelta(minutes=i)
            await df.interaction(t, c, queue_id="q1", started_at=s, answered_at=s + timedelta(seconds=q), queue_time_seconds=q)
        for i, q in ((5, 5), (6, 60)):
            s = base + timedelta(minutes=i)
            await df.interaction(
                t, c, queue_id="q1", started_at=s, answered_at=None, ended_at=s + timedelta(seconds=q),
                queue_time_seconds=q, abandoned=True, talk_time_seconds=0,
            )
        await df.interaction(t, c, direction="outbound", queue_id="q1", started_at=base, queue_time_seconds=0)
        yield {"session": session, "tenant": t, "start": now - timedelta(hours=1), "end": now + timedelta(minutes=1)}
        for model in (MetricsCache, Interaction, Agent, Queue, User, BusinessUnit, Connector):
            await session.execute(delete(model).where(model.tenant_id == t.tenant_id))
        await session.execute(delete(Tenant).where(Tenant.tenant_id == t.tenant_id))
        await session.commit()
    await engine.dispose()


async def test_live_snapshot_has_every_method_and_uses_tenant_default(world):
    from app.services.webhook_recompute import _build_live_snapshot

    snap = await _build_live_snapshot(world["session"], world["tenant"].tenant_id, world["start"], world["end"])
    k = snap["kpis"]
    assert k["service_level_method"] == "offered_minus_short"
    for m, v in EXPECTED.items():
        assert k[f"service_level_realtime__{m}"] == v, m
        assert k[f"sla_today__{m}"] == v, m
    assert k["service_level_realtime"] == 60.0
    assert k["sla_today"] == 60.0
    (q1,) = [q for q in snap["queues"] if q["queue_id"] == "q1"]
    assert q1["sla_pct"] == 60.0
    assert {m: q1[f"sla_pct__{m}"] for m in EXPECTED} == EXPECTED
