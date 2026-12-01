"""Tenant and business-unit (BU) data isolation.

Tests marked ``xfail(strict=True)`` document confirmed defects: they assert the
correct behaviour and currently fail. ``strict=True`` makes the suite go red
once the defect is fixed, so the marker must then be removed.
"""
from __future__ import annotations

import csv
import io
import json
import uuid
from datetime import datetime, timedelta, timezone

import pytest
from jose import jwt

from app.core.config import get_settings
from app.core.security import _normalize_pem_key

pytestmark = pytest.mark.anyio

DAY = {"date_from": "2026-03-23T00:00:00+00:00", "date_to": "2026-03-24T00:00:00+00:00"}


# ---------------------------------------------------------------------------
# Tenant isolation
# ---------------------------------------------------------------------------


@pytest.fixture
async def two_tenants(factory, test_db):
    from app.db.models import Campaign, SavedReport

    data = {}
    for key in ("a", "b"):
        t = await factory.tenant(name=f"Tenant {key.upper()}")
        c = await factory.connector(t)
        await factory.agent(t, c, f"agent-{key}")
        await factory.queue(t, c, f"queue-{key}")
        interactions = [
            await factory.interaction(t, c, agent_id=f"agent-{key}", queue_id=f"queue-{key}", queue_name=f"Q{key}")
            for _ in range(2 if key == "a" else 3)
        ]
        admin = await factory.user(t, role="admin")
        analyst = await factory.user(t, role="analyst")
        report = SavedReport(
            report_id=uuid.uuid4(),
            tenant_id=t.tenant_id,
            owner_id=analyst.user_id,
            name=f"Report {key}",
            config={"metrics": ["total_interactions"], "group_by": "agent", "date_range": DAY},
            schedule={},
        )
        campaign = Campaign(campaign_id=uuid.uuid4(), tenant_id=t.tenant_id, name=f"Camp {key}", campaign_type="outbound")
        test_db.add_all([report, campaign])
        await test_db.commit()
        data[key] = dict(
            tenant=t, connector=c, interactions=interactions, admin=admin, analyst=analyst, report=report, campaign=campaign
        )
    return data


async def test_interactions_list_only_returns_own_tenant(client, factory, two_tenants):
    a = two_tenants["a"]
    res = await client.get("/api/v1/interactions", headers=await factory.auth(a["analyst"]))
    assert res.status_code == 200
    ids = {i["interaction_id"] for i in res.json()["items"]}
    assert ids == {str(i.interaction_id) for i in a["interactions"]}
    assert all(i["tenant_id"] == str(a["tenant"].tenant_id) for i in res.json()["items"])


async def test_interaction_detail_of_other_tenant_is_404(client, factory, two_tenants):
    headers = await factory.auth(two_tenants["a"]["analyst"])
    other = two_tenants["b"]["interactions"][0]
    res = await client.get(f"/api/v1/interactions/{other.interaction_id}", headers=headers)
    assert res.status_code == 404


async def test_agents_and_queues_lists_only_own_tenant(client, factory, two_tenants):
    headers = await factory.auth(two_tenants["a"]["analyst"])
    agents = (await client.get("/api/v1/agents", headers=headers)).json()["items"]
    queues = (await client.get("/api/v1/queues", headers=headers)).json()["items"]
    assert [a["agent_id"] for a in agents] == ["agent-a"]
    assert [q["queue_id"] for q in queues] == ["queue-a"]


async def test_metrics_endpoints_only_count_own_tenant(client, factory, two_tenants):
    headers = await factory.auth(two_tenants["a"]["analyst"])
    summary = await client.get("/api/v1/metrics/summary", params=DAY, headers=headers)
    assert summary.status_code == 200
    assert summary.json()["kpis"]["total_interactions"] == 2

    agents = (await client.get("/api/v1/metrics/agents", params=DAY, headers=headers)).json()
    assert [r["agent_id"] for r in agents] == ["agent-a"]

    queues = (await client.get("/api/v1/metrics/queues", params=DAY, headers=headers)).json()
    assert [r["queue_id"] for r in queues] == ["queue-a"]

    trend = (
        await client.get("/api/v1/metrics/trend", params={**DAY, "metric": "volume", "interval": "day"}, headers=headers)
    ).json()
    assert sum(p["value"] for p in trend) == 2

    heat = (await client.get("/api/v1/metrics/heatmap", params={**DAY, "metric": "volume"}, headers=headers)).json()
    assert sum(c["value"] for c in heat) == 2


async def test_metrics_cache_is_not_shared_between_tenants(client, factory, two_tenants):
    # Same filters for both tenants: the cache key must include the tenant.
    res_a = await client.get("/api/v1/metrics/summary", params=DAY, headers=await factory.auth(two_tenants["a"]["analyst"]))
    res_b = await client.get("/api/v1/metrics/summary", params=DAY, headers=await factory.auth(two_tenants["b"]["analyst"]))
    assert res_a.json()["kpis"]["total_interactions"] == 2
    assert res_b.json()["kpis"]["total_interactions"] == 3


async def test_reports_are_tenant_scoped(client, factory, two_tenants, test_db):
    from app.db.models import SavedReport

    headers = await factory.auth(two_tenants["a"]["analyst"])
    other = two_tenants["b"]["report"]

    listed = (await client.get("/api/v1/reports", headers=headers)).json()["items"]
    assert [r["report_id"] for r in listed] == [str(two_tenants["a"]["report"].report_id)]

    assert (await client.get(f"/api/v1/reports/{other.report_id}", headers=headers)).status_code == 404
    assert (await client.post(f"/api/v1/reports/{other.report_id}/run", headers=headers)).status_code == 404
    for fmt in ("csv", "xlsx", "pdf"):
        res = await client.get(f"/api/v1/reports/{other.report_id}/export", params={"format": fmt}, headers=headers)
        assert res.status_code == 404

    # Update/delete of another tenant's report must not touch it.
    await client.put(
        f"/api/v1/reports/{other.report_id}",
        json={"name": "hijacked", "config": {}},
        headers=headers,
    )
    await client.delete(f"/api/v1/reports/{other.report_id}", headers=headers)
    row = await test_db.get(SavedReport, other.report_id, populate_existing=True)
    assert row is not None
    assert row.name == "Report b"


async def test_connectors_are_tenant_scoped(client, factory, two_tenants, test_db):
    from app.db.models import Connector

    headers = await factory.auth(two_tenants["a"]["admin"])
    other = two_tenants["b"]["connector"]

    listed = (await client.get("/api/v1/connectors", headers=headers)).json()["items"]
    assert [c["connector_id"] for c in listed] == [str(two_tenants["a"]["connector"].connector_id)]
    assert (await client.get(f"/api/v1/connectors/{other.connector_id}", headers=headers)).status_code == 404
    assert (await client.get(f"/api/v1/connectors/{other.connector_id}/status", headers=headers)).status_code == 404

    await client.put(f"/api/v1/connectors/{other.connector_id}", json={"display_name": "x", "webhook_secret": "x"}, headers=headers)
    await client.delete(f"/api/v1/connectors/{other.connector_id}", headers=headers)
    row = await test_db.get(Connector, other.connector_id, populate_existing=True)
    assert row.display_name == "aircall"
    assert row.webhook_secret is None
    assert row.is_active is True


async def test_campaigns_are_tenant_scoped(client, factory, two_tenants):
    headers = await factory.auth(two_tenants["a"]["analyst"])
    res = await client.get("/api/v1/campaigns", headers=headers)
    assert res.status_code == 200
    body = res.json()
    items = body["items"] if isinstance(body, dict) else body
    assert {c["campaign_id"] for c in items} == {str(two_tenants["a"]["campaign"].campaign_id)}
    other = two_tenants["b"]["campaign"]
    assert (await client.get(f"/api/v1/campaigns/{other.campaign_id}", headers=headers)).status_code == 404


async def test_admin_cannot_read_or_modify_other_tenant_users(client, factory, two_tenants, test_db):
    from app.db.models import User

    headers = await factory.auth(two_tenants["a"]["admin"])
    users = (await client.get("/api/v1/admin/users", headers=headers)).json()["items"]
    assert {u["user_id"] for u in users} == {
        str(two_tenants["a"]["admin"].user_id),
        str(two_tenants["a"]["analyst"].user_id),
    }

    victim = two_tenants["b"]["analyst"]
    await client.put(f"/api/v1/admin/users/{victim.user_id}/role", json={"role": "viewer"}, headers=headers)
    await client.delete(f"/api/v1/admin/users/{victim.user_id}", headers=headers)
    await client.put(f"/api/v1/admin/users/{victim.user_id}/business-units", json={"bu_ids": [str(uuid.uuid4())]}, headers=headers)
    row = await test_db.get(User, victim.user_id, populate_existing=True)
    assert row.role == "analyst"
    assert row.is_active is True
    assert row.bu_ids == []


async def test_realtime_snapshot_is_tenant_scoped(client, factory, two_tenants, fake_redis):
    from app.services.realtime_service import RealtimeService

    rt = RealtimeService(fake_redis)
    await rt.set_live_snapshot(two_tenants["a"]["tenant"].tenant_id, {"kpis": {"total_today": 2}})
    await rt.set_live_snapshot(two_tenants["b"]["tenant"].tenant_id, {"kpis": {"total_today": 3}})
    res = await client.get("/api/v1/metrics/realtime", headers=await factory.auth(two_tenants["a"]["analyst"]))
    assert res.json() == {"kpis": {"total_today": 2}}


async def test_token_with_forged_tenant_claim_is_rejected(client, two_tenants):
    # Validly signed token whose tenant_id does not match the user's tenant.
    user = two_tenants["a"]["analyst"]
    settings = get_settings()
    payload = {
        "sub": str(user.user_id),
        "tenant_id": str(two_tenants["b"]["tenant"].tenant_id),
        "role": "admin",
        "type": "access",
        "exp": int((datetime.now(timezone.utc) + timedelta(minutes=5)).timestamp()),
    }
    token = jwt.encode(payload, _normalize_pem_key(settings.JWT_PRIVATE_KEY), algorithm="RS256")
    res = await client.get("/api/v1/interactions", headers={"Authorization": f"Bearer {token}"})
    assert res.status_code == 401


async def test_role_claim_in_token_is_not_trusted(client, two_tenants):
    # Role must come from the DB, not from the JWT.
    user = two_tenants["a"]["analyst"]
    settings = get_settings()
    payload = {
        "sub": str(user.user_id),
        "tenant_id": str(user.tenant_id),
        "role": "admin",
        "type": "access",
        "exp": int((datetime.now(timezone.utc) + timedelta(minutes=5)).timestamp()),
    }
    token = jwt.encode(payload, _normalize_pem_key(settings.JWT_PRIVATE_KEY), algorithm="RS256")
    res = await client.get("/api/v1/admin/users", headers={"Authorization": f"Bearer {token}"})
    assert res.status_code == 403


async def test_deactivated_user_token_is_rejected(client, factory, two_tenants, test_db):
    user = two_tenants["a"]["analyst"]
    headers = await factory.auth(user)
    user.is_active = False
    await test_db.commit()
    assert (await client.get("/api/v1/interactions", headers=headers)).status_code == 401


# ---------------------------------------------------------------------------
# Token type confusion (affects every tenant-scoped endpoint)
# ---------------------------------------------------------------------------


async def test_pre_auth_token_cannot_be_used_as_access_token(client, factory, two_tenants, test_db):
    user = two_tenants["a"]["analyst"]
    user.mfa_enabled = True
    user.mfa_secret = "JBSWY3DPEHPK3PXP"
    await test_db.commit()
    login = await client.post("/api/v1/auth/login", json={"email": user.email, "password": "TestPassword123!"})
    assert login.json()["mfa_required"] is True
    pre_auth = login.json()["pre_auth_token"]
    res = await client.get("/api/v1/interactions", headers={"Authorization": f"Bearer {pre_auth}"})
    assert res.status_code == 401


async def test_refresh_token_cannot_be_used_as_access_token_after_logout(client, two_tenants):
    user = two_tenants["a"]["analyst"]
    login = (await client.post("/api/v1/auth/login", json={"email": user.email, "password": "TestPassword123!"})).json()
    await client.post(
        "/api/v1/auth/logout",
        json={"refresh_token": login["refresh_token"]},
        headers={"Authorization": f"Bearer {login['access_token']}"},
    )
    res = await client.get("/api/v1/interactions", headers={"Authorization": f"Bearer {login['refresh_token']}"})
    assert res.status_code == 401


# ---------------------------------------------------------------------------
# Business-unit isolation
# ---------------------------------------------------------------------------


@pytest.fixture
async def bu_tenant(factory):
    """
    BU tree:  North -> North-East (child),  South.
    Agents:   a-north (North), a-ne (North-East), a-south (South), a-none (no BU)
    Queues:   q-north (North), q-south (South)
    One interaction per agent on 2026-03-23.
    """
    t = await factory.tenant()
    c = await factory.connector(t)
    north = await factory.bu(t, "North")
    ne = await factory.bu(t, "North-East", parent=north)
    south = await factory.bu(t, "South")
    agents = {"a-north": north, "a-ne": ne, "a-south": south, "a-none": None}
    for ext, bu in agents.items():
        await factory.agent(t, c, ext, bu=bu)
    await factory.queue(t, c, "q-north", bu=north)
    await factory.queue(t, c, "q-south", bu=south)
    ints = {}
    for ext in agents:
        q = "q-south" if ext == "a-south" else "q-north"
        ints[ext] = await factory.interaction(t, c, agent_id=ext, agent_name=ext, queue_id=q, queue_name=q, nps_score=10)
    return dict(
        tenant=t,
        connector=c,
        north=north,
        ne=ne,
        south=south,
        interactions=ints,
        north_user=await factory.user(t, role="analyst", bu_ids=[north.bu_id]),
        south_user=await factory.user(t, role="analyst", bu_ids=[south.bu_id]),
        unrestricted=await factory.user(t, role="analyst"),
        admin_with_bu=await factory.user(t, role="admin", bu_ids=[south.bu_id]),
    )


NORTH_AGENTS = {"a-north", "a-ne"}
ALL_AGENTS = {"a-north", "a-ne", "a-south", "a-none"}


async def _agent_ids_from_interactions(client, headers) -> set[str]:
    res = await client.get("/api/v1/interactions", headers=headers)
    assert res.status_code == 200
    return {i["agent_id"] for i in res.json()["items"]}


async def test_bu_user_sees_own_bu_and_descendants_only(client, factory, bu_tenant):
    north = await factory.auth(bu_tenant["north_user"])
    south = await factory.auth(bu_tenant["south_user"])
    assert await _agent_ids_from_interactions(client, north) == NORTH_AGENTS
    assert await _agent_ids_from_interactions(client, south) == {"a-south"}


async def test_unrestricted_and_admin_users_see_everything(client, factory, bu_tenant):
    assert await _agent_ids_from_interactions(client, await factory.auth(bu_tenant["unrestricted"])) == ALL_AGENTS
    # Admins are unrestricted even when bu_ids are set.
    assert await _agent_ids_from_interactions(client, await factory.auth(bu_tenant["admin_with_bu"])) == ALL_AGENTS


async def test_bu_user_cannot_open_interaction_outside_bu(client, factory, bu_tenant):
    headers = await factory.auth(bu_tenant["north_user"])
    south_int = bu_tenant["interactions"]["a-south"]
    unassigned = bu_tenant["interactions"]["a-none"]
    assert (await client.get(f"/api/v1/interactions/{south_int.interaction_id}", headers=headers)).status_code == 404
    assert (await client.get(f"/api/v1/interactions/{unassigned.interaction_id}", headers=headers)).status_code == 404
    own = bu_tenant["interactions"]["a-ne"]
    assert (await client.get(f"/api/v1/interactions/{own.interaction_id}", headers=headers)).status_code == 200


async def test_inactive_child_bu_is_not_inherited(client, factory, bu_tenant, test_db):
    bu_tenant["ne"].is_active = False
    await test_db.commit()
    headers = await factory.auth(bu_tenant["north_user"])
    assert await _agent_ids_from_interactions(client, headers) == {"a-north"}


async def test_bu_filter_on_agent_and_queue_lists(client, factory, bu_tenant):
    headers = await factory.auth(bu_tenant["north_user"])
    agents = {a["agent_id"] for a in (await client.get("/api/v1/agents", headers=headers)).json()["items"]}
    queues = {q["queue_id"] for q in (await client.get("/api/v1/queues", headers=headers)).json()["items"]}
    assert agents == NORTH_AGENTS
    assert queues == {"q-north"}


async def test_bu_filter_on_summary_agents_queues_and_cx(client, factory, bu_tenant):
    headers = await factory.auth(bu_tenant["north_user"])
    summary = (await client.get("/api/v1/metrics/summary", params=DAY, headers=headers)).json()
    assert summary["kpis"]["total_interactions"] == 2

    agents = (await client.get("/api/v1/metrics/agents", params=DAY, headers=headers)).json()
    assert {r["agent_id"] for r in agents} == NORTH_AGENTS

    queues = (await client.get("/api/v1/metrics/queues", params=DAY, headers=headers)).json()
    assert {r["queue_id"] for r in queues} == {"q-north"}
    assert sum(r["calls_offered"] for r in queues) == 2

    cx = (await client.get("/api/v1/metrics/cx", params=DAY, headers=headers)).json()
    assert cx["nps_promoters"] == 2


async def test_bu_scoped_metrics_cache_does_not_leak_between_users(client, factory, bu_tenant):
    # Unrestricted user warms the cache first with identical filters.
    first = await client.get("/api/v1/metrics/summary", params=DAY, headers=await factory.auth(bu_tenant["unrestricted"]))
    assert first.json()["kpis"]["total_interactions"] == 4
    second = await client.get("/api/v1/metrics/summary", params=DAY, headers=await factory.auth(bu_tenant["south_user"]))
    assert second.json()["kpis"]["total_interactions"] == 1


async def test_bu_filter_on_report_run(client, factory, bu_tenant):
    headers = await factory.auth(bu_tenant["north_user"])
    res = await client.post(
        "/api/v1/reports",
        json={"name": "by agent", "config": {"metrics": ["total_interactions"], "group_by": "agent", "date_range": DAY}},
        headers=headers,
    )
    rid = res.json()["report_id"]
    data = (await client.post(f"/api/v1/reports/{rid}/run", headers=headers)).json()["data"]
    assert {r["agent_id"] for r in data} == NORTH_AGENTS


async def test_bu_filter_on_trend(client, factory, bu_tenant):
    headers = await factory.auth(bu_tenant["north_user"])
    trend = (
        await client.get("/api/v1/metrics/trend", params={**DAY, "metric": "volume", "interval": "day"}, headers=headers)
    ).json()
    assert sum(p["value"] for p in trend) == 2


async def test_bu_filter_on_heatmap(client, factory, bu_tenant):
    headers = await factory.auth(bu_tenant["north_user"])
    heat = (await client.get("/api/v1/metrics/heatmap", params={**DAY, "metric": "volume"}, headers=headers)).json()
    assert sum(c["value"] for c in heat) == 2


async def test_bu_filter_on_report_export(client, factory, bu_tenant):
    headers = await factory.auth(bu_tenant["north_user"])
    res = await client.post(
        "/api/v1/reports",
        json={"name": "by agent", "config": {"metrics": ["total_interactions"], "group_by": "agent", "date_range": DAY}},
        headers=headers,
    )
    rid = res.json()["report_id"]
    export = await client.get(f"/api/v1/reports/{rid}/export", params={"format": "csv"}, headers=headers)
    from app.services.report_service import _report_column_header

    rows = list(csv.DictReader(io.StringIO(export.text)))
    agent_col = _report_column_header("agent_id", ["total_interactions"])
    assert {r[agent_col] for r in rows} == NORTH_AGENTS


# ---------------------------------------------------------------------------
# Audit P1-7: contacts that never reached an agent belong to the queue's BU
# ---------------------------------------------------------------------------


async def _add_queue_abandon(factory, bu_tenant, queue_id="q-north"):
    import datetime as _dt

    started = _dt.datetime(2026, 3, 23, 11, 0, tzinfo=_dt.timezone.utc)
    return await factory.interaction(
        bu_tenant["tenant"],
        bu_tenant["connector"],
        agent_id=None,
        queue_id=queue_id,
        queue_name=queue_id,
        started_at=started,
        answered_at=None,
        ended_at=started + _dt.timedelta(seconds=45),
        abandoned=True,
        talk_time_seconds=0,
        queue_time_seconds=45,
    )


async def test_agentless_queue_abandon_visible_to_queue_bu_only(client, factory, bu_tenant):
    await _add_queue_abandon(factory, bu_tenant)
    north = await factory.auth(bu_tenant["north_user"])
    south = await factory.auth(bu_tenant["south_user"])

    n = (await client.get("/api/v1/metrics/summary", params=DAY, headers=north)).json()["kpis"]
    s = (await client.get("/api/v1/metrics/summary", params=DAY, headers=south)).json()["kpis"]
    assert n["total_interactions"] == 3
    assert s["total_interactions"] == 1
    # An agent with no BU stays hidden: the queue rule only applies to agentless contacts.
    assert await _agent_ids_from_interactions(client, north) == NORTH_AGENTS | {None}


async def test_live_event_visibility_uses_same_bu_rule(factory, bu_tenant, test_db):
    from app.services.webhook_recompute import interaction_in_bus

    abandon = await _add_queue_abandon(factory, bu_tenant)
    t = bu_tenant["tenant"].tenant_id
    north = {bu_tenant["north"].bu_id, bu_tenant["ne"].bu_id}
    south = {bu_tenant["south"].bu_id}
    abandon_event = {"agent_id": abandon.agent_id, "queue_id": abandon.queue_id}
    assert await interaction_in_bus(test_db, t, abandon_event, north) is True
    assert await interaction_in_bus(test_db, t, abandon_event, south) is False
    # An agent with no BU stays hidden even on a North queue.
    assert await interaction_in_bus(test_db, t, {"agent_id": "a-none", "queue_id": "q-north"}, north) is False


# ---------------------------------------------------------------------------
# Audit P1-6: adding an SLA column must not drop rows from the other columns
# ---------------------------------------------------------------------------


async def test_report_totals_unchanged_by_sla_column(client, factory, bu_tenant):
    import datetime as _dt

    # Outbound call with no queue: no SLA target, but still an interaction.
    await factory.interaction(
        bu_tenant["tenant"],
        bu_tenant["connector"],
        direction="outbound",
        agent_id="a-north",
        queue_id=None,
        started_at=_dt.datetime(2026, 3, 23, 12, 0, tzinfo=_dt.timezone.utc),
    )
    headers = await factory.auth(bu_tenant["unrestricted"])

    async def run(metrics, group_by=None):
        cfg = {"metrics": metrics, "date_range": DAY}
        if group_by:
            cfg["group_by"] = group_by
        created = await client.post("/api/v1/reports", json={"name": "r", "config": cfg}, headers=headers)
        assert created.status_code in (200, 201), created.text
        rid = created.json()["report_id"]
        res = await client.post(f"/api/v1/reports/{rid}/run", headers=headers)
        assert res.status_code == 200, res.text
        return res.json()["data"]

    def total(data):
        rows = data if isinstance(data, list) else [data]
        return sum(int(r.get("total_interactions") or 0) for r in rows)

    for group_by in (None, "date"):
        without_sla = await run(["total_interactions"], group_by)
        with_sla = await run(["total_interactions", "service_level"], group_by)
        assert total(without_sla) == total(with_sla) == 5
