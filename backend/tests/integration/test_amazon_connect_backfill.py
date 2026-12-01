"""Amazon Connect historical backfill (POST /connectors/{id}/backfill).

The fake client returns the response shapes boto3 gives for SearchContacts,
DescribeContact, ListUsers and ListQueues: DescribeContact uses `Id`, `AgentInfo`
and `QueueInfo`, and timestamps arrive as timezone-aware datetimes.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest
from botocore.exceptions import ClientError
from sqlalchemy import select

from app.db.models import Connector, Interaction

pytestmark = pytest.mark.anyio

T0 = datetime(2026, 11, 20, 9, 0, 0, tzinfo=timezone.utc)
CREDS = {"access_key_id": "AKIA", "secret_access_key": "s", "region": "eu-west-2", "instance_id": "inst-1"}
AGENT_USER_ID = "8b1c2d3e-0000-4000-8000-000000000001"
QUEUE_ID = "5f6a7b8c-0000-4000-8000-000000000002"
QUEUE_ARN = f"arn:aws:connect:eu-west-2:123456789012:instance/inst-1/queue/{QUEUE_ID}"


def _contact(contact_id: str, **overrides) -> dict:
    contact = {
        "Arn": f"arn:aws:connect:eu-west-2:123456789012:instance/inst-1/contact/{contact_id}",
        "Id": contact_id,
        "InitiationMethod": "INBOUND",
        "Channel": "VOICE",
        "QueueInfo": {"Id": QUEUE_ID, "EnqueueTimestamp": T0 + timedelta(seconds=10)},
        "AgentInfo": {
            "Id": AGENT_USER_ID,
            "ConnectedToAgentTimestamp": T0 + timedelta(seconds=40),
            "AgentInitiatedHoldDuration": 20,
            "AfterContactWorkDuration": 45,
        },
        "InitiationTimestamp": T0,
        "ConnectedToSystemTimestamp": T0 + timedelta(seconds=2),
        "DisconnectTimestamp": T0 + timedelta(seconds=340),
        "DisconnectReason": "AGENT_DISCONNECT",
        "LastUpdateTimestamp": T0 + timedelta(seconds=400),
        "Recordings": [{"Location": "connect-bucket/recordings/c-1.wav", "Status": "AVAILABLE"}],
    }
    contact.update(overrides)
    return contact


def _client_error(code: str, op: str) -> ClientError:
    return ClientError({"Error": {"Code": code, "Message": f"{code} message"}}, op)


class FakeConnect:
    def __init__(self, contacts: dict[str, dict], *, search_error: str | None = None, describe_error: str | None = None):
        self.contacts = contacts
        self.search_error = search_error
        self.describe_error = describe_error
        self.search_calls: list[dict] = []

    def list_users(self, **params):
        return {"UserSummaryList": [{"Id": AGENT_USER_ID, "Arn": "arn:user", "Username": "jdoe"}]}

    def list_queues(self, **params):
        return {"QueueSummaryList": [{"Id": QUEUE_ID, "Arn": QUEUE_ARN, "Name": "Billing", "QueueType": "STANDARD"}]}

    def search_contacts(self, **params):
        self.search_calls.append(params)
        if self.search_error:
            raise _client_error(self.search_error, "SearchContacts")
        ids = list(self.contacts)
        # Two pages, to exercise NextToken handling.
        if "NextToken" not in params:
            return {"Contacts": [{"Id": i, "Arn": "arn"} for i in ids[:1]], "NextToken": "page-2" if len(ids) > 1 else None}
        return {"Contacts": [{"Id": i, "Arn": "arn"} for i in ids[1:]]}

    def describe_contact(self, *, InstanceId, ContactId):
        if self.describe_error:
            raise _client_error(self.describe_error, "DescribeContact")
        return {"Contact": self.contacts[ContactId]}


@pytest.fixture
async def org(factory):
    tenant = await factory.tenant(name="Acme")
    connector = await factory.connector(tenant, platform="amazon_connect", credentials=CREDS)
    admin = await factory.user(tenant, role="admin")
    return dict(tenant=tenant, connector=connector, headers=await factory.auth(admin))


def _use(monkeypatch, fake: FakeConnect) -> None:
    import boto3

    monkeypatch.setattr(boto3, "client", lambda *a, **k: fake)


async def _backfill(client, org):
    return await client.post(
        f"/api/v1/connectors/{org['connector'].connector_id}/backfill",
        json={"since": (T0 - timedelta(days=1)).isoformat(), "until": (T0 + timedelta(days=1)).isoformat()},
        headers=org["headers"],
    )


async def test_backfill_saves_describe_contact_records(client, org, test_db, monkeypatch):
    fake = FakeConnect(
        {
            "c-1": _contact("c-1"),
            # Customer hangs up after the agent conversation: not abandoned (AWS sets CUSTOMER_DISCONNECT anyway).
            "c-2": _contact("c-2", DisconnectReason="CUSTOMER_DISCONNECT"),
            # Customer hangs up in queue, never connected to an agent: abandoned.
            "c-3": _contact("c-3", DisconnectReason="CUSTOMER_DISCONNECT", AgentInfo=None),
        }
    )
    _use(monkeypatch, fake)

    res = await _backfill(client, org)

    assert res.status_code == 200, res.text
    assert res.json() == {"status": "ok", "processed": 3}
    assert len(fake.search_calls) == 2 and fake.search_calls[1]["NextToken"] == "page-2"
    rows = {
        r.external_id: r
        for r in (await test_db.execute(select(Interaction).where(Interaction.tenant_id == org["tenant"].tenant_id))).scalars()
    }
    assert set(rows) == {"c-1", "c-2", "c-3"}
    row = rows["c-1"]
    assert row.platform == "amazon_connect"
    assert row.direction == "inbound" and row.channel == "voice"
    # Same keys that webhooks and agent/queue sync use: username and queue ARN.
    assert row.agent_id == "jdoe"
    assert row.queue_id == QUEUE_ARN and row.queue_name == "Billing"
    assert row.duration_seconds == 340
    assert row.queue_time_seconds == 30
    assert row.hold_time_seconds == 20
    assert row.talk_time_seconds == 280
    assert row.wrap_time_seconds == 45
    assert row.recording_url == "connect-bucket/recordings/c-1.wav"
    assert row.abandoned is False
    # ConnectedToAgentTimestamp (SQLite returns naive UTC).
    assert row.answered_at.replace(tzinfo=timezone.utc) == T0 + timedelta(seconds=40)
    assert rows["c-2"].abandoned is False
    assert rows["c-3"].abandoned is True and rows["c-3"].answered_at is None
    assert rows["c-3"].queue_time_seconds == 330  # enqueue to disconnect

    connector = await test_db.get(Connector, org["connector"].connector_id, populate_existing=True)
    assert connector.sync_status == "ok"


async def test_backfill_is_idempotent(client, org, test_db, monkeypatch):
    _use(monkeypatch, FakeConnect({"c-1": _contact("c-1")}))
    assert (await _backfill(client, org)).status_code == 200
    assert (await _backfill(client, org)).status_code == 200
    rows = (await test_db.execute(select(Interaction).where(Interaction.external_id == "c-1"))).scalars().all()
    assert len(rows) == 1


async def test_empty_range_is_ok_with_zero_processed(client, org, monkeypatch):
    _use(monkeypatch, FakeConnect({}))
    res = await _backfill(client, org)
    assert res.status_code == 200
    assert res.json() == {"status": "ok", "processed": 0}


async def test_search_failure_is_reported_not_ok(client, org, test_db, monkeypatch):
    _use(monkeypatch, FakeConnect({"c-1": _contact("c-1")}, search_error="AccessDeniedException"))
    connector_id = org["connector"].connector_id  # the failed request rolls back the shared test session
    res = await _backfill(client, org)
    assert res.status_code == 502
    assert res.json()["detail"] == "Backfill failed: Amazon Connect contact search failed: AccessDeniedException"
    connector = await test_db.get(Connector, connector_id, populate_existing=True)
    assert connector.sync_status.startswith("error: Amazon Connect contact search failed")


async def test_contacts_found_but_none_saved_is_reported_not_ok(client, org, test_db, monkeypatch):
    _use(monkeypatch, FakeConnect({"c-1": _contact("c-1"), "c-2": _contact("c-2")}, describe_error="ThrottlingException"))
    res = await _backfill(client, org)
    assert res.status_code == 502
    assert "Found 2 contacts but none could be imported" in res.json()["detail"]
    assert (await test_db.execute(select(Interaction))).scalars().all() == []


async def test_partial_failure_saves_the_rest(client, org, test_db, monkeypatch):
    # A contact without an Id cannot be keyed; the other one is still imported.
    fake = FakeConnect({"c-1": _contact("c-1"), "c-bad": _contact("c-bad", Id=None)})
    _use(monkeypatch, fake)
    res = await _backfill(client, org)
    assert res.status_code == 200
    assert res.json()["processed"] == 1


async def test_missing_instance_id_is_reported(client, factory, monkeypatch):
    tenant = await factory.tenant(name="NoInstance")
    connector = await factory.connector(
        tenant, platform="amazon_connect", credentials={k: v for k, v in CREDS.items() if k != "instance_id"}
    )
    admin = await factory.user(tenant, role="admin")
    _use(monkeypatch, FakeConnect({}))
    res = await _backfill(client, dict(connector=connector, headers=await factory.auth(admin)))
    assert res.status_code == 502
    assert res.json()["detail"] == "Backfill failed: Connector has no Amazon Connect instance ID"
