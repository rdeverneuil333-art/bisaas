"""Service Level: three selectable calculations, one population (audit P1-5).

Data (queue target 20 s, short-abandon threshold 10 s), shaped like normalised
Amazon Connect contact records:
- 3 inbound calls answered within 20 s (queue 5, 10, 15 s)
- 1 inbound call answered after 40 s
- 1 inbound call abandoned after 5 s in queue (short abandon)
- 1 inbound call abandoned after 60 s in queue
- 1 outbound answered call (queue 0 s): outside the population
- 1 inbound answered call on an unsynced queue: outside the population

met = 3, answered = 4, offered = 6, short = 1
- answered:            3 / 4       = 75.0
- offered:             3 / 6       = 50.0
- offered_minus_short: 3 / (6 - 1) = 60.0

Before the fix the engine divided by every answered interaction in any direction
(6), giving 3 or 4 met (the outbound call has queue time 0) over 6.
"""

import datetime as dt

import pytest

from app.metrics.service_level import sl_all_methods
from app.services.metrics_engine import MetricFilters, MetricsEngine

pytestmark = pytest.mark.asyncio

UTC = dt.timezone.utc
T0 = dt.datetime(2026, 3, 23, 10, 0, tzinfo=UTC)
RANGE = {"date_from": "2026-03-23T00:00:00+00:00", "date_to": "2026-03-24T00:00:00+00:00"}
EXPECTED = {"answered": 75.0, "offered": 50.0, "offered_minus_short": 60.0}


@pytest.fixture
async def world(factory):
    t = await factory.tenant()
    c = await factory.connector(t)
    await factory.queue(t, c, "q1")  # target 20 s, short abandon 10 s (model default)

    def at(minute):
        return T0 + dt.timedelta(minutes=minute)

    for i, q in enumerate((5, 10, 15)):
        await factory.interaction(t, c, queue_id="q1", started_at=at(i), answered_at=at(i) + dt.timedelta(seconds=q), queue_time_seconds=q, agent_id="a1")
    await factory.interaction(t, c, queue_id="q1", started_at=at(5), answered_at=at(5) + dt.timedelta(seconds=40), queue_time_seconds=40, agent_id="a1")
    for i, q in ((6, 5), (7, 60)):
        await factory.interaction(
            t, c, queue_id="q1", started_at=at(i), answered_at=None, ended_at=at(i) + dt.timedelta(seconds=q),
            queue_time_seconds=q, abandoned=True, talk_time_seconds=0, duration_seconds=q,
        )
    await factory.interaction(t, c, direction="outbound", queue_id="q1", started_at=at(8), queue_time_seconds=0, agent_id="a1")
    await factory.interaction(t, c, queue_id="not-synced", started_at=at(9), queue_time_seconds=5, agent_id="a1")
    return {"tenant": t, "connector": c}


def _filters(method=None, **kw):
    return MetricFilters(
        date_from=dt.datetime(2026, 3, 23, tzinfo=UTC),
        date_to=dt.datetime(2026, 3, 24, tzinfo=UTC),
        service_level_method=method,
        **kw,
    )


def test_pure_formulas():
    assert sl_all_methods(3, 4, 6, 1) == EXPECTED
    assert sl_all_methods(0, 0, 0, 0) == {m: None for m in EXPECTED}


async def test_engine_each_method(test_db, world):
    engine = MetricsEngine(test_db)
    tid = world["tenant"].tenant_id
    for method, expected in EXPECTED.items():
        assert await engine.compute("service_level", tid, _filters(method)) == expected, method
        assert await engine.compute("sla_compliance", tid, _filters(method)) == expected, method
    assert await engine.compute("sla_met_count", tid, _filters()) == 3
    assert await engine.compute("sla_breached_count", tid, _filters()) == 1


async def test_engine_uses_tenant_default_and_does_not_serve_stale_cache(test_db, world):
    engine = MetricsEngine(test_db)
    t = world["tenant"]
    assert await engine.compute("service_level", t.tenant_id, _filters()) == EXPECTED["answered"]
    t.settings = {**(t.settings or {}), "service_level_method": "offered"}
    test_db.add(t)
    await test_db.commit()
    assert await engine.compute("service_level", t.tenant_id, _filters()) == EXPECTED["offered"]
    # A view's explicit choice still wins over the tenant default.
    assert await engine.compute("service_level", t.tenant_id, _filters("offered_minus_short")) == 60.0


async def test_sla_trend_follows_method(test_db, world):
    engine = MetricsEngine(test_db)
    tid = world["tenant"].tenant_id
    for method, expected in EXPECTED.items():
        out = await engine.compute("sla_trend", tid, _filters(method, trend_interval="day"))
        assert [b["value"] for b in out["buckets"]] == [expected], method
        assert out["method"] == method


async def test_report_builder_matches_engine(client, factory, world):
    headers = await factory.auth(await factory.user(world["tenant"], role="admin"))
    for method, expected in EXPECTED.items():
        created = await client.post(
            "/api/v1/reports",
            json={
                "name": f"sl {method}",
                "config": {
                    "metrics": ["service_level", "total_interactions"],
                    "group_by": "date",
                    "date_range": RANGE,
                    "service_level_method": method,
                },
            },
            headers=headers,
        )
        assert created.status_code in (200, 201), created.text
        rid = created.json()["report_id"]
        run = await client.post(f"/api/v1/reports/{rid}/run", headers=headers)
        assert run.status_code == 200, run.text
        (row,) = run.json()["data"]
        assert round(float(row["service_level"]), 1) == expected, method
        # The SLA column does not drop the out-of-population rows from other columns.
        assert row["total_interactions"] == 8


async def test_summary_api_param_and_methods_endpoint(client, factory, world):
    headers = await factory.auth(await factory.user(world["tenant"], role="admin"))
    for method, expected in EXPECTED.items():
        r = await client.get(
            "/api/v1/metrics/summary",
            params={**RANGE, "service_level_method": method},
            headers=headers,
        )
        assert r.status_code == 200, r.text
        assert r.json()["kpis"]["service_level"] == expected

    bad = await client.get("/api/v1/metrics/summary", params={**RANGE, "service_level_method": "nope"}, headers=headers)
    assert bad.status_code == 422

    m = await client.get("/api/v1/metrics/service-level-methods", headers=headers)
    assert m.status_code == 200
    body = m.json()
    assert body["default"] == "answered"
    assert [o["id"] for o in body["options"]] == ["answered", "offered", "offered_minus_short"]


async def test_admin_sets_tenant_default(client, factory, world, monkeypatch):
    import app.services.webhook_recompute as wr

    async def no_recompute(*_a, **_k):
        return None

    monkeypatch.setattr(wr, "recompute_tenant_live", no_recompute)
    headers = await factory.auth(await factory.user(world["tenant"], role="admin"))
    current = (await client.get("/api/v1/admin/tenant/realtime-settings", headers=headers)).json()
    assert current["service_level_method"] == "answered"
    r = await client.put(
        "/api/v1/admin/tenant/realtime-settings",
        json={
            "realtime_sla_seconds": current["realtime_sla_seconds"],
            "realtime_sla_percent": current["realtime_sla_percent"],
            "short_abandon_seconds": current["short_abandon_seconds"],
            "service_level_method": "offered_minus_short",
        },
        headers=headers,
    )
    assert r.status_code == 200, r.text
    assert r.json()["service_level_method"] == "offered_minus_short"
    m = (await client.get("/api/v1/metrics/service-level-methods", headers=headers)).json()
    assert m["default"] == "offered_minus_short"


def test_dashboard_widget_overlays_selected_live_value():
    from app.services.dashboard_service import build_widget

    f = _filters("offered")
    w = build_widget("service_level", 50.0, f)
    assert w["realtime_key"] == "sla_today__offered"
    assert w["service_level_method"] == "offered"
    assert build_widget("service_level", 75.0, _filters())["realtime_key"] == "sla_today"


async def test_queues_endpoint_uses_same_definition(client, factory, world):
    headers = await factory.auth(await factory.user(world["tenant"], role="admin"))
    for method, expected in EXPECTED.items():
        rows = (await client.get(
            "/api/v1/metrics/queues", params={**RANGE, "service_level_method": method}, headers=headers
        )).json()
        (q1,) = [r for r in rows if r["queue_id"] == "q1"]
        assert q1["service_level"] == expected, method
        assert {m: q1[f"service_level__{m}"] for m in EXPECTED} == EXPECTED
