"""Admin endpoints (/api/v1/admin/*) and connector management permissions."""
from __future__ import annotations

import uuid

import pytest
from sqlalchemy import func, select

from app.db.models import Agent, BusinessUnit, Connector, Disposition, Queue, Tenant, User

pytestmark = pytest.mark.anyio

ADMIN_ENDPOINTS = [
    ("GET", "/api/v1/admin/users", None),
    ("POST", "/api/v1/admin/users/invite", {"email": "x@example.com"}),
    ("PUT", f"/api/v1/admin/users/{uuid.uuid4()}/role", {"role": "viewer"}),
    ("DELETE", f"/api/v1/admin/users/{uuid.uuid4()}", None),
    ("PUT", f"/api/v1/admin/users/{uuid.uuid4()}/business-units", {"bu_ids": []}),
    ("GET", "/api/v1/admin/business-units", None),
    ("POST", "/api/v1/admin/business-units", {"name": "x"}),
    ("PUT", f"/api/v1/admin/business-units/{uuid.uuid4()}", {"name": "x"}),
    ("DELETE", f"/api/v1/admin/business-units/{uuid.uuid4()}", None),
    ("PUT", "/api/v1/admin/agents/a1/business-unit", {"bu_id": None}),
    ("PUT", "/api/v1/admin/queues/q1/business-unit", {"bu_id": None}),
    ("GET", "/api/v1/admin/usage", None),
    ("PUT", "/api/v1/admin/tenant/mfa", {"mfa_required": True}),
    ("PUT", "/api/v1/admin/tenant/timezone", {"timezone": "UTC"}),
    ("GET", "/api/v1/admin/tenant/realtime-settings", None),
    ("GET", "/api/v1/admin/dispositions", None),
    ("POST", "/api/v1/admin/dispositions", {"external_id": "x", "name": "x"}),
    ("PUT", f"/api/v1/admin/dispositions/{uuid.uuid4()}", {"name": "x"}),
    ("DELETE", f"/api/v1/admin/dispositions/{uuid.uuid4()}", None),
    ("POST", "/api/v1/admin/dispositions/sync", None),
]


@pytest.fixture
async def org(factory):
    t = await factory.tenant(name="Acme")
    c = await factory.connector(t)
    admin = await factory.user(t, role="admin")
    return dict(tenant=t, connector=c, admin=admin, headers=await factory.auth(admin))


async def _call(client, method, url, body, headers=None):
    return await client.request(method, url, json=body, headers=headers or {})


@pytest.mark.parametrize("role", ["supervisor", "analyst", "viewer", "agent"])
@pytest.mark.parametrize("method,url,body", ADMIN_ENDPOINTS)
async def test_non_admin_roles_are_forbidden(client, factory, org, role, method, url, body):
    user = await factory.user(org["tenant"], role=role)
    res = await _call(client, method, url, body, await factory.auth(user))
    assert res.status_code == 403


@pytest.mark.parametrize("method,url,body", ADMIN_ENDPOINTS)
async def test_unauthenticated_is_401(client, method, url, body):
    res = await _call(client, method, url, body)
    assert res.status_code == 401


# --- users ------------------------------------------------------------------


async def test_invite_creates_user_who_can_log_in(client, org, monkeypatch, test_db):
    from app.services.email_service import EmailService

    sent = {}

    async def fake_invite(self, email, temp_password, tenant_name):
        sent.update(email=email, password=temp_password, tenant=tenant_name)

    monkeypatch.setattr(EmailService, "send_invite", fake_invite)
    res = await client.post(
        "/api/v1/admin/users/invite",
        json={"email": "new.analyst@example.com", "full_name": "New", "role": "analyst"},
        headers=org["headers"],
    )
    assert res.status_code == 200
    user = await test_db.get(User, uuid.UUID(res.json()["user_id"]))
    assert user.tenant_id == org["tenant"].tenant_id
    assert user.role == "analyst"
    assert sent["email"] == "new.analyst@example.com" and sent["tenant"] == "Acme"

    login = await client.post("/api/v1/auth/login", json={"email": "new.analyst@example.com", "password": sent["password"]})
    assert login.status_code == 200


async def test_invite_rejects_invalid_email(client, org):
    res = await client.post("/api/v1/admin/users/invite", json={"email": "not-an-email"}, headers=org["headers"])
    assert res.status_code == 422


async def test_invite_duplicate_email_returns_409(client, factory, org):
    existing = await factory.user(org["tenant"])
    res = await client.post("/api/v1/admin/users/invite", json={"email": existing.email}, headers=org["headers"])
    assert res.status_code == 409


async def test_unknown_roles_are_rejected(client, factory, org):
    res1 = await client.post(
        "/api/v1/admin/users/invite", json={"email": "r@example.com", "role": "owner"}, headers=org["headers"]
    )
    user = await factory.user(org["tenant"])
    res2 = await client.put(f"/api/v1/admin/users/{user.user_id}/role", json={"role": "Admin"}, headers=org["headers"])
    assert res1.status_code == 422
    assert res2.status_code == 422


async def test_list_users(client, factory, org):
    other = await factory.user(org["tenant"], role="viewer", bu_ids=[uuid.uuid4()])
    items = (await client.get("/api/v1/admin/users", headers=org["headers"])).json()["items"]
    by_id = {u["user_id"]: u for u in items}
    assert set(by_id) == {str(org["admin"].user_id), str(other.user_id)}
    assert by_id[str(other.user_id)]["role"] == "viewer"
    assert len(by_id[str(other.user_id)]["bu_ids"]) == 1
    assert "hashed_password" not in by_id[str(other.user_id)]


async def test_change_role_and_agent_link(client, factory, org, test_db):
    user = await factory.user(org["tenant"], role="viewer")
    res = await client.put(
        f"/api/v1/admin/users/{user.user_id}/role", json={"role": "agent", "agent_id": "ag-9"}, headers=org["headers"]
    )
    assert res.status_code == 200
    row = await test_db.get(User, user.user_id, populate_existing=True)
    assert (row.role, row.agent_id) == ("agent", "ag-9")
    missing = await client.put(f"/api/v1/admin/users/{user.user_id}/role", json={}, headers=org["headers"])
    assert missing.status_code == 400


async def test_role_change_takes_effect_on_existing_token(client, factory, org):
    user = await factory.user(org["tenant"], role="analyst")
    headers = await factory.auth(user)
    assert (await client.get("/api/v1/reports", headers=headers)).status_code == 200
    await client.put(f"/api/v1/admin/users/{user.user_id}/role", json={"role": "agent"}, headers=org["headers"])
    assert (await client.get("/api/v1/reports", headers=headers)).status_code == 403


async def test_deactivated_user_loses_access_and_cannot_log_in_or_refresh(client, factory, org):
    user = await factory.user(org["tenant"], role="analyst")
    login = (await client.post("/api/v1/auth/login", json={"email": user.email, "password": "TestPassword123!"})).json()
    assert (await client.delete(f"/api/v1/admin/users/{user.user_id}", headers=org["headers"])).status_code == 200
    headers = {"Authorization": f"Bearer {login['access_token']}"}
    assert (await client.get("/api/v1/reports", headers=headers)).status_code == 401
    relog = await client.post("/api/v1/auth/login", json={"email": user.email, "password": "TestPassword123!"})
    assert relog.status_code == 401
    refresh = await client.post("/api/v1/auth/refresh", json={"refresh_token": login["refresh_token"]})
    assert refresh.status_code == 401


async def test_assign_user_business_units(client, factory, org, test_db):
    user = await factory.user(org["tenant"])
    bu = await factory.bu(org["tenant"], "North")
    res = await client.put(
        f"/api/v1/admin/users/{user.user_id}/business-units", json={"bu_ids": [str(bu.bu_id)]}, headers=org["headers"]
    )
    assert res.status_code == 200
    assert (await test_db.get(User, user.user_id, populate_existing=True)).bu_ids == [str(bu.bu_id)]
    await client.put(f"/api/v1/admin/users/{user.user_id}/business-units", json={"bu_ids": []}, headers=org["headers"])
    assert (await test_db.get(User, user.user_id, populate_existing=True)).bu_ids == []


# --- business units ---------------------------------------------------------


async def test_business_unit_crud_and_tree(client, org, test_db):
    h = org["headers"]
    parent = (await client.post("/api/v1/admin/business-units", json={"name": "North"}, headers=h)).json()["bu_id"]
    child = (
        await client.post("/api/v1/admin/business-units", json={"name": "North-East", "parent_bu_id": parent}, headers=h)
    ).json()["bu_id"]
    tree = (await client.get("/api/v1/admin/business-units", headers=h)).json()["items"]
    assert [n["name"] for n in tree] == ["North"]
    assert [c["bu_id"] for c in tree[0]["children"]] == [child]

    await client.put(f"/api/v1/admin/business-units/{child}", json={"name": "NE"}, headers=h)
    await client.delete(f"/api/v1/admin/business-units/{parent}", headers=h)
    p = await test_db.get(BusinessUnit, uuid.UUID(parent), populate_existing=True)
    c = await test_db.get(BusinessUnit, uuid.UUID(child), populate_existing=True)
    assert p.is_active is False
    assert c.name == "NE" and c.parent_bu_id == uuid.UUID(parent)


async def test_foreign_tenant_business_unit_ids_are_rejected(client, factory, org):
    other = await factory.tenant()
    foreign = await factory.bu(other, "Foreign")
    user = await factory.user(org["tenant"])
    r1 = await client.post(
        "/api/v1/admin/business-units", json={"name": "x", "parent_bu_id": str(foreign.bu_id)}, headers=org["headers"]
    )
    r2 = await client.put(
        f"/api/v1/admin/users/{user.user_id}/business-units", json={"bu_ids": [str(foreign.bu_id)]}, headers=org["headers"]
    )
    assert 400 <= r1.status_code < 500
    assert 400 <= r2.status_code < 500


async def test_assign_agent_and_queue_business_unit_only_in_own_tenant(client, factory, org, test_db):
    t, c = org["tenant"], org["connector"]
    other = await factory.tenant()
    oc = await factory.connector(other)
    await factory.agent(t, c, "a1")
    await factory.agent(other, oc, "a1")
    await factory.queue(t, c, "q1")
    await factory.queue(other, oc, "q1")
    bu = await factory.bu(t, "North")
    h = org["headers"]
    assert (await client.put("/api/v1/admin/agents/a1/business-unit", json={"bu_id": str(bu.bu_id)}, headers=h)).status_code == 200
    assert (await client.put("/api/v1/admin/queues/q1/business-unit", json={"bu_id": str(bu.bu_id)}, headers=h)).status_code == 200

    agent_bus = dict((await test_db.execute(select(Agent.tenant_id, Agent.bu_id).execution_options(populate_existing=True))).all())
    queue_bus = dict((await test_db.execute(select(Queue.tenant_id, Queue.bu_id).execution_options(populate_existing=True))).all())
    assert agent_bus == {t.tenant_id: bu.bu_id, other.tenant_id: None}
    assert queue_bus == {t.tenant_id: bu.bu_id, other.tenant_id: None}


# --- tenant settings / usage ------------------------------------------------


async def test_usage_counts_this_month_for_own_tenant(client, factory, org):
    from datetime import datetime, timedelta, timezone

    now = datetime.now(timezone.utc)
    month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    t, c = org["tenant"], org["connector"]
    await factory.interaction(t, c, started_at=month_start + timedelta(seconds=1))
    await factory.interaction(t, c, started_at=month_start - timedelta(days=1))  # last month
    other = await factory.tenant()
    await factory.interaction(other, await factory.connector(other), started_at=month_start + timedelta(seconds=1))
    await factory.user(t, is_active=False)
    body = (await client.get("/api/v1/admin/usage", headers=org["headers"])).json()
    assert body["month"] == month_start.strftime("%Y-%m")
    assert body["interactions_count"] == 1
    assert body["active_users"] == 1


async def test_tenant_mfa_policy_is_reflected_in_me(client, org):
    h = org["headers"]
    assert (await client.put("/api/v1/admin/tenant/mfa", json={"mfa_required": True}, headers=h)).json() == {"mfa_required": True}
    me = (await client.get("/api/v1/auth/me", headers=h)).json()
    assert me["tenant"]["mfa_required"] is True
    assert me["mfa_setup_required"] is True


async def test_tenant_timezone_validation(client, org, test_db):
    h = org["headers"]
    ok = await client.put("/api/v1/admin/tenant/timezone", json={"timezone": "Africa/Johannesburg"}, headers=h)
    assert ok.status_code == 200
    assert (await test_db.get(Tenant, org["tenant"].tenant_id, populate_existing=True)).timezone == "Africa/Johannesburg"
    bad = await client.put("/api/v1/admin/tenant/timezone", json={"timezone": "Mars/Olympus"}, headers=h)
    assert bad.status_code == 422


async def test_realtime_settings_round_trip_and_validation(client, org, monkeypatch):
    import app.services.webhook_recompute as wr

    recomputed = []

    async def fake_recompute(tenant_id, **_k):
        recomputed.append(tenant_id)

    monkeypatch.setattr(wr, "recompute_tenant_live", fake_recompute)
    h = org["headers"]
    body = {"realtime_sla_seconds": 30, "realtime_sla_percent": 90.0, "short_abandon_seconds": 5}
    assert (await client.put("/api/v1/admin/tenant/realtime-settings", json=body, headers=h)).status_code == 200
    # Omitting service_level_method keeps the default calculation.
    assert (await client.get("/api/v1/admin/tenant/realtime-settings", headers=h)).json() == {**body, "service_level_method": "answered"}
    assert recomputed == [org["tenant"].tenant_id]
    bad = {**body, "realtime_sla_percent": 150}
    assert (await client.put("/api/v1/admin/tenant/realtime-settings", json=bad, headers=h)).status_code == 422


# --- dispositions -----------------------------------------------------------


async def test_disposition_crud(client, org, test_db):
    h = org["headers"]
    created = (
        await client.post(
            "/api/v1/admin/dispositions", json={"external_id": "d1", "name": "Sale", "category": "positive"}, headers=h
        )
    ).json()
    did = created["disposition_id"]
    assert created["is_active"] is True
    items = (await client.get("/api/v1/admin/dispositions", headers=h)).json()["items"]
    assert [d["disposition_id"] for d in items] == [did]
    upd = await client.put(f"/api/v1/admin/dispositions/{did}", json={"name": "Closed sale"}, headers=h)
    assert upd.json()["name"] == "Closed sale"
    assert (await client.delete(f"/api/v1/admin/dispositions/{did}", headers=h)).json() == {"deleted": True}
    assert (await test_db.get(Disposition, uuid.UUID(did), populate_existing=True)).is_active is False


async def test_other_tenant_disposition_is_404(client, factory, org, test_db):
    other = await factory.tenant()
    d = Disposition(disposition_id=uuid.uuid4(), tenant_id=other.tenant_id, external_id="x", name="Theirs")
    test_db.add(d)
    await test_db.commit()
    h = org["headers"]
    assert (await client.put(f"/api/v1/admin/dispositions/{d.disposition_id}", json={"name": "Mine"}, headers=h)).status_code == 404
    assert (await client.delete(f"/api/v1/admin/dispositions/{d.disposition_id}", headers=h)).status_code == 404
    items = (await client.get("/api/v1/admin/dispositions", headers=h)).json()["items"]
    assert items == []


# --- connectors (managed outside /admin) -----------------------------------


@pytest.mark.parametrize("role", ["viewer", "agent", "analyst"])
async def test_only_admins_can_manage_connectors(client, factory, org, test_db, role):
    user = await factory.user(org["tenant"], role=role)
    h = await factory.auth(user)
    cid = org["connector"].connector_id
    create = await client.post(
        "/api/v1/connectors", json={"platform": "aircall", "credentials": {"api_id": "x"}}, headers=h
    )
    update = await client.put(f"/api/v1/connectors/{cid}", json={"webhook_secret": "attacker"}, headers=h)
    delete = await client.delete(f"/api/v1/connectors/{cid}", headers=h)
    assert (create.status_code, update.status_code, delete.status_code) == (403, 403, 403)
    row = await test_db.get(Connector, cid, populate_existing=True)
    assert row.webhook_secret is None and row.is_active is True


async def test_connector_responses_never_include_credentials(client, org):
    h = org["headers"]
    res = await client.post(
        "/api/v1/connectors",
        json={"platform": "aircall", "credentials": {"api_token": "s3cret"}, "webhook_secret": "w"},
        headers=h,
    )
    cid = res.json()["connector_id"]
    for url in ("/api/v1/connectors", f"/api/v1/connectors/{cid}", f"/api/v1/connectors/{cid}/status"):
        body = (await client.get(url, headers=h)).text
        assert "s3cret" not in body and "credentials" not in body and '"w"' not in body


@pytest.mark.parametrize("platform", ["five9", "zendesk", "freshdesk", "dialpad", "genesys"])
async def test_unbuilt_connector_platforms_are_rejected(client, org, platform):
    h = org["headers"]
    create = await client.post("/api/v1/connectors", json={"platform": platform, "credentials": {}}, headers=h)
    check = await client.post("/api/v1/connectors/test", json={"platform": platform, "credentials": {}}, headers=h)
    assert (create.status_code, check.status_code) == (422, 422)


async def test_credentials_can_be_checked_without_saving_a_connector(client, org, test_db):
    from sqlalchemy import func, select

    h = org["headers"]
    before = (await test_db.execute(select(func.count()).select_from(Connector))).scalar_one()
    res = await client.post(
        "/api/v1/connectors/test",
        json={"platform": "amazon_connect", "credentials": {"access_key_id": "AKIA", "region": "eu-west-2"}},
        headers=h,
    )
    assert res.status_code == 400
    assert res.json()["detail"] == "Missing Amazon Connect credentials: secret_access_key, instance_id"
    after = (await test_db.execute(select(func.count()).select_from(Connector))).scalar_one()
    assert after == before


async def test_failed_provider_check_is_400_not_401(client, org, monkeypatch):
    # A 401 from our API would make the web app treat it as an expired session and sign out.
    import requests

    class Resp:
        status_code = 401

    monkeypatch.setattr(requests, "get", lambda *a, **k: Resp())
    res = await client.post(
        "/api/v1/connectors/test", json={"platform": "aircall", "credentials": {"api_key": "bad"}}, headers=org["headers"]
    )
    assert res.status_code == 400
    assert res.json()["detail"] == "Aircall credentials test failed"


@pytest.mark.parametrize("role", ["viewer", "analyst"])
async def test_only_admins_can_check_new_credentials(client, factory, org, role):
    user = await factory.user(org["tenant"], role=role)
    res = await client.post(
        "/api/v1/connectors/test",
        json={"platform": "aircall", "credentials": {"api_key": "x"}},
        headers=await factory.auth(user),
    )
    assert res.status_code == 403
