"""Audit P2-4: day, hour and day-of-week buckets follow the tenant's time zone.

Tenant in Africa/Johannesburg (UTC+2, no daylight saving). A call at 23:30 UTC on
Sunday 22 March is 01:30 on Monday 23 March local time.
"""

import datetime as dt

import pytest

from app.services.metrics_engine import MetricFilters, MetricsEngine
from app.services.tenant_time import local_day_bounds

pytestmark = pytest.mark.asyncio

UTC = dt.timezone.utc
LATE = dt.datetime(2026, 3, 22, 23, 30, tzinfo=UTC)   # Mon 01:30 local
NOON = dt.datetime(2026, 3, 23, 10, 0, tzinfo=UTC)    # Mon 12:00 local
RANGE = {"date_from": "2026-03-22T22:00:00+00:00", "date_to": "2026-03-23T22:00:00+00:00"}


@pytest.fixture
async def jnb(factory):
    t = await factory.tenant(timezone="Africa/Johannesburg")
    c = await factory.connector(t)
    for ts in (LATE, NOON):
        await factory.interaction(t, c, started_at=ts, answered_at=ts, ended_at=ts + dt.timedelta(minutes=5))
    return t


def test_local_day_bounds():
    start, end = local_day_bounds("Africa/Johannesburg", dt.datetime(2026, 3, 22, 23, 30, tzinfo=UTC))
    assert start == dt.datetime(2026, 3, 22, 22, 0, tzinfo=UTC)
    assert end == dt.datetime(2026, 3, 23, 22, 0, tzinfo=UTC)


async def test_report_group_by_date_uses_tenant_day(client, factory, jnb):
    headers = await factory.auth(await factory.user(jnb, role="admin"))
    created = await client.post(
        "/api/v1/reports",
        json={"name": "d", "config": {"metrics": ["total_interactions"], "group_by": "date", "date_range": RANGE}},
        headers=headers,
    )
    assert created.status_code in (200, 201), created.text
    rid = created.json()["report_id"]
    data = (await client.post(f"/api/v1/reports/{rid}/run", headers=headers)).json()["data"]
    assert [(str(r["date"])[:10], r["total_interactions"]) for r in data] == [("2026-03-23", 2)]


async def test_engine_heatmap_and_daily_trend_use_tenant_time(test_db, jnb):
    engine = MetricsEngine(test_db)
    f = MetricFilters(
        date_from=dt.datetime(2026, 3, 22, 22, 0, tzinfo=UTC),
        date_to=dt.datetime(2026, 3, 23, 22, 0, tzinfo=UTC),
        trend_interval="day",
    )
    heat = await engine.compute("volume_heatmap", jnb.tenant_id, f)
    monday = 1
    assert heat["values"][monday][1] == 1 and heat["values"][monday][12] == 1
    assert sum(map(sum, heat["values"])) == 2

    trend = await engine.compute("volume_trend", jnb.tenant_id, f)
    assert [(b["key"][:10], b["value"]) for b in trend["buckets"]] == [("2026-03-23", 2)]
