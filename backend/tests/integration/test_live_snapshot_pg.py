"""Live snapshot builder BU filtering, against real Postgres (the builder uses Postgres-only SQL).

Runs when TEST_POSTGRES_URL points at a migrated database (CI sets this up); skipped otherwise.
"""
from __future__ import annotations

import os
import uuid
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.db.models import Agent, BusinessUnit, Connector, Interaction, MetricsCache, Tenant, User

PG_URL = os.environ.get("TEST_POSTGRES_URL")
pytestmark = [
    pytest.mark.anyio,
    pytest.mark.skipif(not PG_URL, reason="TEST_POSTGRES_URL not set"),
]


@pytest.fixture
async def pg():
    from tests.integration.conftest import DataFactory

    engine = create_async_engine(PG_URL)
    factory_ = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)
    async with factory_() as session:
        df = DataFactory(session, None)
        t = await df.tenant()
        c = await df.connector(t)
        north = await df.bu(t, "North")
        north_east = await df.bu(t, "North East", parent=north)
        south = await df.bu(t, "South")
        await df.agent(t, c, "a-north", bu=north, name="North Agent")
        await df.agent(t, c, "a-ne", bu=north_east, name="NE Agent")
        await df.agent(t, c, "a-south", bu=south, name="South Agent")
        now = datetime.now(timezone.utc)
        start = now - timedelta(minutes=30)
        for agent, n in (("a-north", 2), ("a-ne", 1), ("a-south", 4)):
            for _ in range(n):
                await df.interaction(t, c, agent_id=agent, agent_name=agent, started_at=start)
        # Waiting call with no agent yet: tenant-wide only.
        await df.interaction(t, c, started_at=now - timedelta(minutes=1), answered_at=None, ended_at=None)
        analyst = await df.user(t, role="analyst", bu_ids=[north.bu_id])
        yield {
            "session": session,
            "tenant": t,
            "north": north,
            "north_east": north_east,
            "analyst": analyst,
            "start": now - timedelta(hours=1),
            "end": now + timedelta(minutes=1),
        }
        for model in (MetricsCache, Interaction, Agent, User, BusinessUnit, Connector):
            await session.execute(delete(model).where(model.tenant_id == t.tenant_id))
        await session.execute(delete(Tenant).where(Tenant.tenant_id == t.tenant_id))
        await session.commit()
    await engine.dispose()


async def test_tenant_snapshot_counts_everything(pg):
    from app.services.webhook_recompute import _build_live_snapshot

    snap = await _build_live_snapshot(pg["session"], pg["tenant"].tenant_id, pg["start"], pg["end"])
    assert snap["kpis"]["total_today"] == 8.0
    assert {a["agent_id"] for a in snap["agents_presence"]} == {"a-north", "a-ne", "a-south"}


async def test_restricted_snapshot_counts_only_allowed_bus(pg):
    from app.services.webhook_recompute import _build_live_snapshot, allowed_live_bu_ids

    session, analyst = pg["session"], pg["analyst"]
    allowed = await allowed_live_bu_ids(session, analyst)
    assert allowed == {pg["north"].bu_id, pg["north_east"].bu_id}
    snap = await _build_live_snapshot(
        session, pg["tenant"].tenant_id, pg["start"], pg["end"], user=analyst, allowed_bu_ids=allowed
    )
    kpis = snap["kpis"]
    assert kpis["total_today"] == 3.0
    assert kpis["calls_offered"] == 3.0
    assert kpis["active_now"] == 0.0
    assert {a["agent_id"] for a in snap["agents_presence"]} == {"a-north", "a-ne"}
    assert {row.get("agent_name") for row in snap["feed"]} <= {"a-north", "a-ne"}
    assert len(snap["feed"]) == 3
    assert sum(h["count"] for h in snap["hourly_volume"]) == 3
