"""Live dashboard BU scoping: /metrics/realtime and the snapshot service.

The snapshot builder uses Postgres-only SQL, so here it is replaced by a recorder; the builder's
own BU filtering is covered against Postgres in test_live_snapshot_pg.py.
"""
from __future__ import annotations

import pytest

from app.services.realtime_service import RealtimeService

pytestmark = pytest.mark.anyio


@pytest.fixture
def builds(monkeypatch):
    import app.services.webhook_recompute as wr

    calls: list[dict] = []

    async def fake_build(session, tenant_id, date_from, date_to, *, user=None, allowed_bu_ids=None):
        calls.append({"tenant_id": tenant_id, "user": user, "allowed": set(allowed_bu_ids or ())})
        return {"kpis": {"total_today": 1.0}, "queues": [], "feed": [], "scoped": True}

    monkeypatch.setattr(wr, "_build_live_snapshot", fake_build)
    return calls


@pytest.fixture
async def org(factory):
    t = await factory.tenant()
    north = await factory.bu(t, "North")
    north_east = await factory.bu(t, "North East", parent=north)
    south = await factory.bu(t, "South")
    return {
        "tenant": t,
        "north": north,
        "north_east": north_east,
        "south": south,
        "admin": await factory.user(t, role="admin"),
        "open_analyst": await factory.user(t, role="analyst"),
        "north_analyst": await factory.user(t, role="analyst", bu_ids=[north.bu_id]),
    }


async def _publish_tenant_snapshot(fake_redis, tenant_id, snapshot_at="2026-12-01T08:00:00+00:00"):
    await RealtimeService(fake_redis).set_live_snapshot(
        tenant_id, {"kpis": {"total_today": 99.0}, "queues": [], "feed": [], "snapshot_at": snapshot_at}
    )


@pytest.mark.parametrize("who", ["admin", "open_analyst"])
async def test_unrestricted_users_get_the_tenant_snapshot(client, factory, org, fake_redis, builds, who):
    await _publish_tenant_snapshot(fake_redis, org["tenant"].tenant_id)
    res = await client.get("/api/v1/metrics/realtime", headers=await factory.auth(org[who]))
    assert res.json()["kpis"]["total_today"] == 99.0
    assert builds == []


async def test_restricted_user_gets_a_snapshot_for_their_bus_and_descendants(client, factory, org, fake_redis, builds):
    await _publish_tenant_snapshot(fake_redis, org["tenant"].tenant_id)
    res = await client.get("/api/v1/metrics/realtime", headers=await factory.auth(org["north_analyst"]))
    body = res.json()
    assert body.get("scoped") is True
    assert body["kpis"]["total_today"] != 99.0
    assert len(builds) == 1
    assert builds[0]["allowed"] == {org["north"].bu_id, org["north_east"].bu_id}
    assert builds[0]["user"].user_id == org["north_analyst"].user_id


async def test_restricted_snapshot_is_cached_until_the_tenant_snapshot_changes(client, factory, org, fake_redis, builds):
    tid = org["tenant"].tenant_id
    h = await factory.auth(org["north_analyst"])
    await _publish_tenant_snapshot(fake_redis, tid, "2026-12-01T08:00:00+00:00")
    await client.get("/api/v1/metrics/realtime", headers=h)
    await client.get("/api/v1/metrics/realtime", headers=h)
    assert len(builds) == 1
    await _publish_tenant_snapshot(fake_redis, tid, "2026-12-01T08:00:05+00:00")
    await client.get("/api/v1/metrics/realtime", headers=h)
    assert len(builds) == 2


async def test_users_with_different_bus_do_not_share_a_cached_snapshot(client, factory, org, fake_redis, builds):
    tid = org["tenant"].tenant_id
    south_analyst = await factory.user(org["tenant"], role="analyst", bu_ids=[org["south"].bu_id])
    await _publish_tenant_snapshot(fake_redis, tid)
    await client.get("/api/v1/metrics/realtime", headers=await factory.auth(org["north_analyst"]))
    await client.get("/api/v1/metrics/realtime", headers=await factory.auth(south_analyst))
    assert [c["allowed"] for c in builds] == [
        {org["north"].bu_id, org["north_east"].bu_id},
        {org["south"].bu_id},
    ]


async def test_new_interaction_event_carries_agent_id():
    from types import SimpleNamespace

    from app.services.webhook_recompute import build_new_interaction_event_payload

    payload = build_new_interaction_event_payload("i-1", SimpleNamespace(agent_id="ag-7", started_at=None))
    assert payload["agent_id"] == "ag-7"
