"""Webhook intake: signature checks, tenant binding, persistence and live-update trigger.

The webhook routes open their own DB engine via create_engine_from_settings(), so
the tests point that at the in-memory test engine and replace the background
recompute task with a recorder.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import uuid

import pytest
from sqlalchemy import func, select

from app.db.models import Disposition, Interaction
from app.services.crypto.fernet import encrypt_json

pytestmark = pytest.mark.anyio

AIRCALL_TOKEN = "aircall-webhook-token"
AMAZON_SECRET = "amazon-webhook-secret"


def _sign(secret: str, body: bytes) -> str:
    return hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()


@pytest.fixture
def recompute_calls(monkeypatch, test_db):
    import app.api.v1.routers.webhooks as webhooks

    calls: list[dict] = []

    async def fake_recompute(tenant_id, *, new_interaction=None):
        calls.append({"tenant_id": tenant_id, "new_interaction": new_interaction})

    monkeypatch.setattr(webhooks, "create_engine_from_settings", lambda *_a, **_k: test_db.bind)
    monkeypatch.setattr(webhooks, "recompute_tenant_live", fake_recompute)
    return calls


@pytest.fixture
async def aircall(factory):
    tenant = await factory.tenant()
    connector = await factory.connector(
        tenant, platform="aircall", credentials={"encrypted": encrypt_json({"webhook_token": AIRCALL_TOKEN})}
    )
    return tenant, connector


@pytest.fixture
async def amazon(factory):
    tenant = await factory.tenant()
    connector = await factory.connector(tenant, platform="amazon_connect", webhook_secret=AMAZON_SECRET)
    return tenant, connector


def _aircall_body(event: str = "call.ended", call_id: int = 1001, **payload) -> bytes:
    data = {
        "id": call_id,
        "direction": "inbound",
        "started_at": 1774260000,
        "answered_at": 1774260010,
        "ended_at": 1774260310,
        "duration": 310,
        "talking_time": 300,
        "waiting_time": 10,
        "missed": False,
        "voicemail": False,
        "user": {"id": 77, "name": "Agent Smith"},
        "team": {"id": 5, "name": "Support"},
        "tags": [],
    }
    data.update(payload)
    return json.dumps({"event": event, "data": None, "payload": data}).encode()


async def _post_aircall(client, connector_id, body: bytes, signature: str | None):
    headers = {"Content-Type": "application/json"}
    if signature is not None:
        headers["X-Aircall-Signature"] = signature
    return await client.post(f"/api/v1/webhooks/aircall/{connector_id}", content=body, headers=headers)


async def _count(test_db, **where) -> int:
    stmt = select(func.count()).select_from(Interaction)
    for k, v in where.items():
        stmt = stmt.where(getattr(Interaction, k) == v)
    return int(await test_db.scalar(stmt))


# ---------------------------------------------------------------------------
# Aircall
# ---------------------------------------------------------------------------


async def test_aircall_valid_webhook_is_saved_and_triggers_live_update(client, test_db, aircall, recompute_calls):
    tenant, connector = aircall
    body = _aircall_body()
    res = await _post_aircall(client, connector.connector_id, body, _sign(AIRCALL_TOKEN, body))
    assert res.status_code == 200, res.text
    assert res.json() == {"status": "ok"}

    row = (await test_db.execute(select(Interaction).where(Interaction.external_id == "1001"))).scalar_one()
    assert row.tenant_id == tenant.tenant_id
    assert row.connector_id == connector.connector_id
    assert row.platform == "aircall"
    assert row.agent_id == "77"
    assert row.agent_name == "Agent Smith"
    assert row.queue_id == "5"
    assert row.duration_seconds == 310
    assert row.queue_time_seconds == 10
    assert row.abandoned is False

    assert len(recompute_calls) == 1
    call = recompute_calls[0]
    assert call["tenant_id"] == tenant.tenant_id
    assert call["new_interaction"]["interaction_id"] == str(row.interaction_id)
    assert call["new_interaction"]["agent_name"] == "Agent Smith"


async def test_aircall_non_final_event_also_emits_new_interaction(client, aircall, recompute_calls):
    # Current contract: every accepted event emits new_interaction alongside snapshot/kpi_update.
    _, connector = aircall
    body = _aircall_body(event="call.answered")
    res = await _post_aircall(client, connector.connector_id, body, _sign(AIRCALL_TOKEN, body))
    assert res.status_code == 200
    assert recompute_calls[0]["new_interaction"]["agent_name"] == "Agent Smith"


async def test_aircall_missing_signature_is_rejected(client, test_db, aircall, recompute_calls):
    _, connector = aircall
    res = await _post_aircall(client, connector.connector_id, _aircall_body(), None)
    assert res.status_code == 401
    assert await _count(test_db) == 0
    assert recompute_calls == []


async def test_aircall_bad_signature_is_rejected(client, test_db, aircall, recompute_calls):
    _, connector = aircall
    body = _aircall_body()
    res = await _post_aircall(client, connector.connector_id, body, _sign("wrong-token", body))
    assert res.status_code == 401
    assert await _count(test_db) == 0
    assert recompute_calls == []


async def test_aircall_signature_over_different_body_is_rejected(client, test_db, aircall, recompute_calls):
    _, connector = aircall
    signed = _aircall_body(duration=10)
    tampered = _aircall_body(duration=9999)
    res = await _post_aircall(client, connector.connector_id, tampered, _sign(AIRCALL_TOKEN, signed))
    assert res.status_code == 401
    assert await _count(test_db) == 0


async def test_aircall_connector_without_token_rejects_everything(client, factory, test_db, recompute_calls):
    tenant = await factory.tenant()
    connector = await factory.connector(tenant, platform="aircall", credentials={"encrypted": encrypt_json({"api_id": "x"})})
    body = _aircall_body()
    # Empty secret must not validate an HMAC computed with an empty key.
    res = await _post_aircall(client, connector.connector_id, body, _sign("", body))
    assert res.status_code == 401
    assert await _count(test_db) == 0


async def test_aircall_connector_with_empty_credentials_is_rejected(client, factory, recompute_calls):
    tenant = await factory.tenant()
    connector = await factory.connector(tenant, platform="aircall", credentials={})
    body = _aircall_body()
    res = await _post_aircall(client, connector.connector_id, body, _sign(AIRCALL_TOKEN, body))
    assert res.status_code == 401


async def test_unknown_connector_returns_404(client, recompute_calls):
    body = _aircall_body()
    res = await _post_aircall(client, uuid.uuid4(), body, _sign(AIRCALL_TOKEN, body))
    assert res.status_code == 404


async def test_webhook_is_bound_to_the_connectors_tenant(client, factory, test_db, aircall, recompute_calls):
    """A signature made with tenant A's token cannot push data into tenant B's connector."""
    _, connector_a = aircall
    tenant_b = await factory.tenant()
    connector_b = await factory.connector(
        tenant_b, platform="aircall", credentials={"encrypted": encrypt_json({"webhook_token": "tenant-b-token"})}
    )
    body = _aircall_body(call_id=2002)
    res = await _post_aircall(client, connector_b.connector_id, body, _sign(AIRCALL_TOKEN, body))
    assert res.status_code == 401
    assert await _count(test_db, tenant_id=tenant_b.tenant_id) == 0


async def test_repeated_event_upserts_instead_of_duplicating(client, test_db, aircall, recompute_calls):
    _, connector = aircall
    first = _aircall_body(event="call.answered", duration=None)
    final = _aircall_body(event="call.ended", duration=420)
    for body in (first, final, final):
        res = await _post_aircall(client, connector.connector_id, body, _sign(AIRCALL_TOKEN, body))
        assert res.status_code == 200
    assert await _count(test_db, external_id="1001") == 1
    row = (await test_db.execute(select(Interaction).where(Interaction.external_id == "1001"))).scalar_one()
    await test_db.refresh(row)
    assert row.duration_seconds == 420


async def test_same_call_id_in_two_tenants_is_kept_separate(client, factory, test_db, aircall, recompute_calls):
    _, connector_a = aircall
    tenant_b = await factory.tenant()
    connector_b = await factory.connector(
        tenant_b, platform="aircall", credentials={"encrypted": encrypt_json({"webhook_token": "tenant-b-token"})}
    )
    body = _aircall_body(call_id=3003)
    assert (await _post_aircall(client, connector_a.connector_id, body, _sign(AIRCALL_TOKEN, body))).status_code == 200
    assert (await _post_aircall(client, connector_b.connector_id, body, _sign("tenant-b-token", body))).status_code == 200
    assert await _count(test_db, external_id="3003") == 2


async def test_missed_call_is_stored_as_abandoned(client, test_db, aircall, recompute_calls):
    _, connector = aircall
    body = _aircall_body(call_id=4004, missed=True, answered_at=None)
    assert (await _post_aircall(client, connector.connector_id, body, _sign(AIRCALL_TOKEN, body))).status_code == 200
    row = (await test_db.execute(select(Interaction).where(Interaction.external_id == "4004"))).scalar_one()
    assert row.abandoned is True
    assert recompute_calls[0]["new_interaction"]["abandoned"] is True


async def test_aircall_tag_links_existing_disposition(client, test_db, aircall, recompute_calls):
    tenant, connector = aircall
    disp = Disposition(
        disposition_id=uuid.uuid4(), tenant_id=tenant.tenant_id, external_id="t1", name="Sale", is_active=True
    )
    test_db.add(disp)
    await test_db.commit()
    body = _aircall_body(call_id=5005, tags=[{"id": 1, "name": "Sale"}])
    assert (await _post_aircall(client, connector.connector_id, body, _sign(AIRCALL_TOKEN, body))).status_code == 200
    row = (await test_db.execute(select(Interaction).where(Interaction.external_id == "5005"))).scalar_one()
    await test_db.refresh(row)
    assert row.disposition_name == "Sale"
    assert row.disposition_id == disp.disposition_id


async def test_disposition_from_other_tenant_is_not_linked(client, factory, test_db, aircall, recompute_calls):
    _, connector = aircall
    other = await factory.tenant()
    test_db.add(Disposition(disposition_id=uuid.uuid4(), tenant_id=other.tenant_id, external_id="t1", name="Sale"))
    await test_db.commit()
    body = _aircall_body(call_id=6006, tags=[{"id": 1, "name": "Sale"}])
    assert (await _post_aircall(client, connector.connector_id, body, _sign(AIRCALL_TOKEN, body))).status_code == 200
    row = (await test_db.execute(select(Interaction).where(Interaction.external_id == "6006"))).scalar_one()
    assert row.disposition_id is None


async def test_late_partial_event_does_not_erase_final_data(client, test_db, aircall, recompute_calls):
    _, connector = aircall
    ended = _aircall_body(event="call.ended", call_id=7007)
    answered = _aircall_body(event="call.answered", call_id=7007)
    for body in (ended, answered):
        assert (await _post_aircall(client, connector.connector_id, body, _sign(AIRCALL_TOKEN, body))).status_code == 200
    row = (await test_db.execute(select(Interaction).where(Interaction.external_id == "7007"))).scalar_one()
    await test_db.refresh(row)
    assert row.ended_at is not None
    assert row.duration_seconds == 310


async def test_deactivated_connector_rejects_webhooks(client, factory, test_db, recompute_calls):
    tenant = await factory.tenant()
    connector = await factory.connector(
        tenant,
        platform="aircall",
        is_active=False,
        credentials={"encrypted": encrypt_json({"webhook_token": AIRCALL_TOKEN})},
    )
    body = _aircall_body(call_id=8008)
    res = await _post_aircall(client, connector.connector_id, body, _sign(AIRCALL_TOKEN, body))
    assert res.status_code in (403, 404, 410)
    assert await _count(test_db, external_id="8008") == 0


async def test_signed_payload_without_call_id_returns_4xx(client, aircall, recompute_calls):
    _, connector = aircall
    body = json.dumps({"event": "call.ended", "payload": {"direction": "inbound"}}).encode()
    res = await _post_aircall(client, connector.connector_id, body, _sign(AIRCALL_TOKEN, body))
    assert 400 <= res.status_code < 500


async def test_malformed_connector_id_returns_4xx(client, recompute_calls):
    body = _aircall_body()
    res = await _post_aircall(client, "not-a-uuid", body, _sign(AIRCALL_TOKEN, body))
    assert 400 <= res.status_code < 500


# ---------------------------------------------------------------------------
# Amazon Connect
# ---------------------------------------------------------------------------


def _amazon_body(event: str = "ContactDisconnected", contact_id: str = "c-1", **contact) -> bytes:
    data = {
        "ContactId": contact_id,
        "InitiationMethod": "INBOUND",
        "Channel": "VOICE",
        "InitiationTimestamp": 1774260000,
        "ConnectedToSystemTimestamp": 1774260005,
        "DisconnectTimestamp": 1774260300,
        "Agent": {"Username": "jdoe", "Name": "J Doe", "AgentInteractionDuration": 280},
        "Queue": {"ARN": "arn:queue/1", "Name": "Billing", "Duration": 5},
    }
    data.update(contact)
    return json.dumps({"event": event, "payload": data}).encode()


async def _post_amazon(client, connector_id, body: bytes, signature: str | None, header="X-Amazon-Signature"):
    headers = {"Content-Type": "application/json"}
    if signature is not None:
        headers[header] = signature
    return await client.post(f"/api/v1/webhooks/amazon_connect/{connector_id}", content=body, headers=headers)


@pytest.mark.parametrize("header", ["X-Amazon-Signature", "X-Signature", "X-Webhook-Signature"])
async def test_amazon_valid_webhook_is_saved(client, test_db, amazon, recompute_calls, header):
    tenant, connector = amazon
    body = _amazon_body()
    res = await _post_amazon(client, connector.connector_id, body, _sign(AMAZON_SECRET, body), header=header)
    assert res.status_code == 200, res.text
    row = (await test_db.execute(select(Interaction).where(Interaction.external_id == "c-1"))).scalar_one()
    assert row.tenant_id == tenant.tenant_id
    assert row.platform == "amazon_connect"
    assert row.agent_id == "jdoe"
    assert row.queue_name == "Billing"
    assert recompute_calls[0]["new_interaction"]["interaction_id"] == str(row.interaction_id)


async def test_amazon_missing_or_bad_signature_is_rejected(client, test_db, amazon, recompute_calls):
    _, connector = amazon
    body = _amazon_body()
    assert (await _post_amazon(client, connector.connector_id, body, None)).status_code == 401
    assert (await _post_amazon(client, connector.connector_id, body, _sign("nope", body))).status_code == 401
    assert await _count(test_db) == 0
    assert recompute_calls == []


async def test_amazon_connector_without_secret_rejects_everything(client, factory, test_db, recompute_calls):
    tenant = await factory.tenant()
    connector = await factory.connector(tenant, platform="amazon_connect", webhook_secret=None)
    body = _amazon_body()
    assert (await _post_amazon(client, connector.connector_id, body, _sign("", body))).status_code == 401
    assert await _count(test_db) == 0


# Audit P1-1 / P2-2: abandon semantics and out-of-order events (Amazon Connect contact records).


async def test_customer_hanging_up_after_talking_to_an_agent_is_not_abandoned(client, test_db, amazon, recompute_calls):
    # AWS sets CUSTOMER_DISCONNECT whenever the customer hangs up, even after talking to an agent.
    _, connector = amazon
    body = _amazon_body(contact_id="c-5005", DisconnectReason="CUSTOMER_DISCONNECT")
    assert (await _post_amazon(client, connector.connector_id, body, _sign(AMAZON_SECRET, body))).status_code == 200
    row = (await test_db.execute(select(Interaction).where(Interaction.external_id == "c-5005"))).scalar_one()
    assert row.abandoned is False
    assert row.answered_at is not None
    assert recompute_calls[0]["new_interaction"]["abandoned"] is False


async def test_customer_hanging_up_in_queue_is_abandoned(client, test_db, amazon, recompute_calls):
    _, connector = amazon
    body = _amazon_body(contact_id="c-5006", DisconnectReason="CUSTOMER_DISCONNECT", Agent=None)
    assert (await _post_amazon(client, connector.connector_id, body, _sign(AMAZON_SECRET, body))).status_code == 200
    row = (await test_db.execute(select(Interaction).where(Interaction.external_id == "c-5006"))).scalar_one()
    assert row.abandoned is True
    assert row.answered_at is None
    assert recompute_calls[0]["new_interaction"]["abandoned"] is True


async def test_late_progress_event_does_not_undo_abandoned(client, test_db, amazon, recompute_calls):
    _, connector = amazon
    disconnected = _amazon_body(event="ContactDisconnected", contact_id="c-5007", Agent=None)
    connected = _amazon_body(event="ContactConnected", contact_id="c-5007", Agent=None)
    for body in (disconnected, connected):
        assert (await _post_amazon(client, connector.connector_id, body, _sign(AMAZON_SECRET, body))).status_code == 200
    row = (await test_db.execute(select(Interaction).where(Interaction.external_id == "c-5007"))).scalar_one()
    await test_db.refresh(row)
    assert row.abandoned is True
    assert row.raw_payload["event"] == "ContactDisconnected"


async def test_supervisor_monitor_contact_is_ignored(client, test_db, amazon, recompute_calls):
    _, connector = amazon
    body = _amazon_body(contact_id="c-5008", InitiationMethod="MONITOR")
    res = await _post_amazon(client, connector.connector_id, body, _sign(AMAZON_SECRET, body))
    assert res.status_code == 200 and res.json() == {"status": "ignored"}
    assert await _count(test_db, external_id="c-5008") == 0


