"""Audit P2-3 live snapshot fixes, against real Postgres (the builder uses Postgres-only SQL).

Runs when TEST_POSTGRES_URL points at a migrated database; skipped otherwise.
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


@pytest.fixture
async def world():
    from tests.integration.conftest import DataFactory

    engine = create_async_engine(PG_URL)
    factory_ = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)
    async with factory_() as session:
        df = DataFactory(session, None)
        t = await df.tenant()
        c = await df.connector(t)
        north = await df.bu(t, "North")
        await df.agent(t, c, "long-call", bu=north, name="Long Call")
        await df.agent(t, c, "finished", bu=north, name="Finished")
        await df.queue(t, c, "q1", bu=north)
        now = datetime.now(timezone.utc)
        # On a call for 10 minutes (older than the old 5 minute window).
        await df.interaction(
            t, c, agent_id="long-call", queue_id="q1", started_at=now - timedelta(minutes=10),
            answered_at=now - timedelta(minutes=9, seconds=50), ended_at=None, queue_time_seconds=10,
        )
        # Finished call in the same queue: must not count as an agent on call.
        await df.interaction(t, c, agent_id="finished", queue_id="q1", started_at=now - timedelta(minutes=30))
        # Waiting in queue for about 60 s.
        await df.interaction(
            t, c, queue_id="q1", started_at=now - timedelta(seconds=60), answered_at=None, ended_at=None,
        )
        # Answered outbound call: not part of inbound answered or ASA.
        await df.interaction(
            t, c, direction="outbound", agent_id="finished", started_at=now - timedelta(minutes=20),
            queue_time_seconds=500,
        )
        yield {"session": session, "tenant": t, "start": now - timedelta(hours=1), "end": now + timedelta(minutes=1)}
        for model in (MetricsCache, Interaction, Agent, Queue, User, BusinessUnit, Connector):
            await session.execute(delete(model).where(model.tenant_id == t.tenant_id))
        await session.execute(delete(Tenant).where(Tenant.tenant_id == t.tenant_id))
        await session.commit()
    await engine.dispose()


async def test_live_presence_queue_and_answered_figures(world):
    from app.services.webhook_recompute import _build_live_snapshot

    snap = await _build_live_snapshot(world["session"], world["tenant"].tenant_id, world["start"], world["end"])
    status = {a["agent_id"]: a["status"] for a in snap["agents_presence"]}
    assert status == {"long-call": "on_call", "finished": "available"}

    (q1,) = [q for q in snap["queues"] if q["queue_id"] == "q1"]
    assert q1["agents_on_call"] == 1
    assert q1["waiting"] == 1
    assert 55 <= q1["longest_wait"] <= 120  # the waiting call, not the 10 minute talking call

    kpis = snap["kpis"]
    assert kpis["calls_offered"] == 3
    assert kpis["calls_answered"] == 2  # inbound only: long-call and finished
    assert kpis["calls_answered"] <= kpis["calls_offered"]
    assert kpis["avg_speed_of_answer"] == 10
