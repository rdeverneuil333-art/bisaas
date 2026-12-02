"""KPI definitions decided by Rob on 2026-12-02 (metric audit PR B).

Outbound records follow the Amazon Connect contact record data model and arrive through the
contact event webhook: InitiationMethod OUTBOUND, Campaign.CampaignId, CustomerEndpoint,
ConnectedToSystemTimestamp only when the customer endpoint answered, DisconnectReason and
AnsweringMachineDetectionStatus.

Campaign calls (numbers A to G):
  c1  A  answered, HUMAN_ANSWERED                      answered (a contact)
  c2  B  answered, VOICEMAIL_BEEP                      voicemail (not a contact)
  c3  C  unanswered, TELECOM_UNANSWERED, AMD_UNANSWERED no answer
  c4  C  unanswered, TELECOM_ORIGINATOR_CANCEL         no answer (60 s outbound cancel)
  c5  D  unanswered, TELECOM_BUSY                      busy
  c6  D  connected to a SIT_TONE_BUSY tone             busy (not answered)
  c7  E  unanswered, TELECOM_NUMBER_INVALID            invalid number
  c8  F  unanswered, TELECOM_POTENTIAL_BLOCKING        network failure
  c9  F  EXPIRED                                       not dialled
  c10 G  OUTBOUND_ATTEMPT_FAILED                       not dialled

dials = 8 (c9, c10 are not dials), contacts = 1
contact rate 12.5, voicemail rate 12.5, no answer 25.0, busy 25.0, invalid 12.5,
network failure 12.5, not dialled count 2.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import hmac
import json

import pytest
from sqlalchemy import select

from app.db.models import Interaction
from app.metrics.definitions import elapsed_hours, per_hour
from app.metrics.dial_outcome import classify_dial_outcome
from app.services.metrics_engine import MetricFilters, MetricsEngine

pytestmark = pytest.mark.anyio

UTC = dt.timezone.utc
SECRET = "amazon-webhook-secret"
AC_CAMPAIGN_ID = "0b7a3a52-6c4f-4cb5-9f0b-1f1d0c7d2a11"
T0 = dt.datetime(2026, 11, 20, 9, 0, tzinfo=UTC)
CREDS = {"access_key_id": "AKIA", "secret_access_key": "s", "region": "eu-west-2", "instance_id": "inst-1"}
PHONES = {k: f"+4477009001{i:02d}" for i, k in enumerate("ABCDEFG")}
RANGE = {"date_from": "2026-11-20T00:00:00+00:00", "date_to": "2026-11-21T00:00:00+00:00"}


def _iso(t: dt.datetime) -> str:
    return t.strftime("%Y-%m-%dT%H:%M:%SZ")


def _ctr(contact_id: str, lead: str, minute: int, *, answered: bool, reason: str, amd: str | None = None) -> dict:
    started = T0 + dt.timedelta(minutes=minute)
    payload = {
        "AWSAccountId": "123456789012",
        "ContactId": contact_id,
        "InitiationMethod": "OUTBOUND",
        "Channel": "VOICE",
        "InstanceARN": "arn:aws:connect:eu-west-2:123456789012:instance/inst-1",
        "InitiationTimestamp": _iso(started),
        "DisconnectTimestamp": _iso(started + dt.timedelta(seconds=95 if answered else 60)),
        "DisconnectReason": reason,
        "Campaign": {"CampaignId": AC_CAMPAIGN_ID},
        "CustomerEndpoint": {"Type": "TELEPHONE_NUMBER", "Address": PHONES[lead]},
        "SystemEndpoint": {"Type": "TELEPHONE_NUMBER", "Address": "+442071234567"},
        "Queue": {"ARN": "arn:aws:connect:eu-west-2:123456789012:instance/inst-1/queue/q-1", "Name": "Outbound"},
        "Attributes": {},
    }
    if answered:
        payload["ConnectedToSystemTimestamp"] = _iso(started + dt.timedelta(seconds=8))
        payload["Agent"] = {"Username": "jdoe", "AgentInteractionDuration": 80, "AfterContactWorkDuration": 20}
    if amd:
        payload["AnsweringMachineDetectionStatus"] = amd
    return {"event": "ContactDisconnected", "payload": payload}


CALLS = [
    _ctr("c1", "A", 0, answered=True, reason="AGENT_DISCONNECT", amd="HUMAN_ANSWERED"),
    _ctr("c2", "B", 1, answered=True, reason="CONTACT_FLOW_DISCONNECT", amd="VOICEMAIL_BEEP"),
    _ctr("c3", "C", 2, answered=False, reason="TELECOM_UNANSWERED", amd="AMD_UNANSWERED"),
    _ctr("c4", "C", 3, answered=False, reason="TELECOM_ORIGINATOR_CANCEL"),
    _ctr("c5", "D", 4, answered=False, reason="TELECOM_BUSY"),
    _ctr("c6", "D", 5, answered=True, reason="CONTACT_FLOW_DISCONNECT", amd="SIT_TONE_BUSY"),
    _ctr("c7", "E", 6, answered=False, reason="TELECOM_NUMBER_INVALID"),
    _ctr("c8", "F", 7, answered=False, reason="TELECOM_POTENTIAL_BLOCKING"),
    _ctr("c9", "F", 8, answered=False, reason="EXPIRED"),
    _ctr("c10", "G", 9, answered=False, reason="OUTBOUND_ATTEMPT_FAILED"),
]
OUTCOMES = {
    "c1": "answered", "c2": "voicemail", "c3": "no_answer", "c4": "no_answer", "c5": "busy",
    "c6": "busy", "c7": "invalid_number", "c8": "network_failure", "c9": "not_dialled", "c10": "not_dialled",
}
EXPECTED = {
    "total_dials": 8.0,
    "contacts_reached": 1.0,
    "contact_rate": 12.5,
    "outbound_voicemail_rate": 12.5,
    "outbound_no_answer_rate": 25.0,
    "outbound_busy_rate": 25.0,
    "outbound_invalid_number_rate": 12.5,
    "outbound_network_failure_rate": 12.5,
    "outbound_no_answer_count": 2.0,
    "outbound_busy_count": 2.0,
    "outbound_invalid_number_count": 1.0,
    "outbound_network_failure_count": 1.0,
    "outbound_not_dialled_count": 2.0,
}


def _sign(body: bytes) -> str:
    return hmac.new(SECRET.encode(), body, hashlib.sha256).hexdigest()


@pytest.fixture
def webhook_db(monkeypatch, test_db):
    import app.api.v1.routers.webhooks as webhooks

    async def no_recompute(tenant_id, *, new_interaction=None):
        return None

    monkeypatch.setattr(webhooks, "create_engine_from_settings", lambda *_a, **_k: test_db.bind)
    monkeypatch.setattr(webhooks, "recompute_tenant_live", no_recompute)


@pytest.fixture
async def campaign_world(client, factory, test_db, webhook_db):
    tenant = await factory.tenant()
    connector = await factory.connector(tenant, platform="amazon_connect", webhook_secret=SECRET, credentials=CREDS)
    headers = await factory.auth(await factory.user(tenant, role="admin"))
    res = await client.post(
        "/api/v1/campaigns",
        json={"name": "Renewals", "campaign_type": "predictive", "status": "active", "external_id": AC_CAMPAIGN_ID},
        headers=headers,
    )
    assert res.status_code == 200, res.text
    campaign_id = res.json()["campaign_id"]
    res = await client.post(
        f"/api/v1/campaigns/{campaign_id}/contacts/import",
        json={"contacts": [{"phone_number": p} for p in PHONES.values()]},
        headers=headers,
    )
    assert res.status_code == 200, res.text
    for event in CALLS:
        body = json.dumps(event).encode()
        r = await client.post(
            f"/api/v1/webhooks/amazon_connect/{connector.connector_id}",
            content=body,
            headers={"Content-Type": "application/json", "X-Amazon-Signature": _sign(body)},
        )
        assert r.status_code == 200, r.text
    return dict(tenant=tenant, headers=headers, campaign_id=campaign_id)


def _filters(**kw) -> MetricFilters:
    return MetricFilters(date_from=dt.datetime(2026, 11, 20, tzinfo=UTC), date_to=dt.datetime(2026, 11, 21, tzinfo=UTC), **kw)


# -- No Answer split and never-dialled calls ----------------------------------------------


@pytest.mark.parametrize(
    "connected,reason,amd,expected",
    [
        (True, "AGENT_DISCONNECT", "HUMAN_ANSWERED", "answered"),
        (True, "CUSTOMER_DISCONNECT", None, "answered"),
        (True, "CONTACT_FLOW_DISCONNECT", "VOICEMAIL_NO_BEEP", "voicemail"),
        (False, "TELECOM_UNANSWERED", None, "no_answer"),
        (False, "TELECOM_TIMEOUT", None, "no_answer"),
        (False, "TELECOM_ORIGINATOR_CANCEL", None, "no_answer"),
        (False, None, None, "no_answer"),
        (False, "TELECOM_BUSY", None, "busy"),
        (True, "CUSTOMER_DISCONNECT", "SIT_TONE_BUSY", "busy"),
        (False, "TELECOM_NUMBER_INVALID", None, "invalid_number"),
        (False, "CONTACT_FLOW_DISCONNECT", "SIT_TONE_INVALID_NUMBER", "invalid_number"),
        (False, "TELECOM_PROBLEM", None, "network_failure"),
        (False, "TELECOM_POTENTIAL_BLOCKING", None, "network_failure"),
        (False, "CONTACT_FLOW_DISCONNECT", "SIT_TONE_DETECTED", "network_failure"),
        (False, "EXPIRED", None, "not_dialled"),
        (False, "OUTBOUND_DESTINATION_ENDPOINT_ERROR", None, "not_dialled"),
        (False, "OUTBOUND_RESOURCE_ERROR", None, "not_dialled"),
        (False, "OUTBOUND_ATTEMPT_FAILED", None, "not_dialled"),
        (False, "OUTBOUND_PREVIEW_DISCARDED", None, "not_dialled"),
        (True, "CONTACT_FLOW_DISCONNECT", "FAX_MACHINE_DETECTED", "other"),
        (False, "CUSTOMER_CONNECTION_NOT_ESTABLISHED", None, "other"),
        (True, "CUSTOMER_DISCONNECT", "AMD_UNRESOLVED", "answered"),
    ],
)
def test_classify_dial_outcome(connected, reason, amd, expected):
    assert classify_dial_outcome(connected, reason, amd) == expected


async def test_ingested_outcomes(test_db, campaign_world):
    rows = (
        await test_db.execute(
            select(Interaction.external_id, Interaction.dial_outcome, Interaction.answered_at, Interaction.dial_attempt_number)
            .where(Interaction.tenant_id == campaign_world["tenant"].tenant_id)
        )
    ).all()
    by_id = {r.external_id: r for r in rows}
    assert {k: r.dial_outcome for k, r in by_id.items()} == OUTCOMES
    # Connected to a busy tone: not answered, so not a contact.
    assert by_id["c6"].answered_at is None


async def test_engine_outbound_definitions(test_db, campaign_world):
    engine = MetricsEngine(test_db)
    tid = campaign_world["tenant"].tenant_id
    for metric, expected in EXPECTED.items():
        assert await engine.compute(metric, tid, _filters()) == expected, metric


async def test_report_builder_matches_engine(client, campaign_world):
    headers = campaign_world["headers"]
    created = await client.post(
        "/api/v1/reports",
        json={"name": "outcomes", "config": {"metrics": list(EXPECTED), "group_by": "date", "date_range": RANGE}},
        headers=headers,
    )
    assert created.status_code in (200, 201), created.text
    run = await client.post(f"/api/v1/reports/{created.json()['report_id']}/run", headers=headers)
    assert run.status_code == 200, run.text
    (row,) = run.json()["data"]
    assert {m: round(float(row[m]), 2) for m in EXPECTED} == EXPECTED


# -- Abandon Rate --------------------------------------------------------------------------


@pytest.fixture
async def abandon_world(factory, test_db):
    """Inbound on q1 (short threshold 10 s, model default) and q2 (threshold 30 s):
    q1: answered, answered, abandon 5 s (short), abandon 40 s (counted)
    q2: answered, abandon 20 s (short under q2's 30 s threshold)
    outbound unanswered call: No Answer, not an abandon
    counted = 1, offered = 6, short = 2 -> 1 / 4 = 25.0
    """
    t = await factory.tenant()
    c = await factory.connector(t)
    await factory.queue(t, c, "q1")
    q2 = await factory.queue(t, c, "q2")
    q2.short_abandon_seconds = 30
    test_db.add(q2)
    await test_db.commit()
    for q in ("q1", "q1", "q2"):
        await factory.interaction(t, c, queue_id=q, agent_id="a1")
    for q, wait in (("q1", 5), ("q1", 40), ("q2", 20)):
        await factory.interaction(
            t, c, queue_id=q, answered_at=None, abandoned=True, queue_time_seconds=wait, talk_time_seconds=0
        )
    await factory.interaction(
        t, c, direction="outbound", answered_at=None, abandoned=True, queue_time_seconds=None,
        dial_outcome="no_answer", talk_time_seconds=0,
    )
    return t


async def test_abandon_rate_definition(test_db, abandon_world):
    engine = MetricsEngine(test_db)
    tid = abandon_world.tenant_id
    f = MetricFilters(date_from=dt.datetime(2026, 3, 23, tzinfo=UTC), date_to=dt.datetime(2026, 3, 24, tzinfo=UTC))
    assert await engine.compute("abandon_rate", tid, f) == 25.0
    assert await engine.compute("true_abandon_rate", tid, f) == 25.0
    assert await engine.compute("abandoned_count", tid, f) == 3.0
    assert await engine.compute("short_abandoned_count", tid, f) == 2.0


# -- Per-hour and Escalation -----------------------------------------------------------------


def test_elapsed_hours_capped_at_now():
    start = dt.datetime(2026, 12, 2, 0, 0, tzinfo=UTC)
    end = dt.datetime(2026, 12, 3, 0, 0, tzinfo=UTC)
    now = dt.datetime(2026, 12, 2, 6, 0, tzinfo=UTC)
    assert elapsed_hours(start, end, now) == 6.0
    assert per_hour(30, start, end, now) == 5.0
    assert elapsed_hours(start, end, end + dt.timedelta(days=1)) == 24.0
    assert per_hour(30, end, end + dt.timedelta(hours=1), now) == 0.0  # range in the future


async def test_escalation_is_one_or_more_transfers(factory, test_db):
    t = await factory.tenant()
    c = await factory.connector(t)
    for transfers in (0, 0, 1, 2):
        await factory.interaction(t, c, transfer_count=transfers, transferred=transfers > 0)
    f = MetricFilters(date_from=dt.datetime(2026, 3, 23, tzinfo=UTC), date_to=dt.datetime(2026, 3, 24, tzinfo=UTC))
    assert await MetricsEngine(test_db).compute("escalation_rate", t.tenant_id, f) == 50.0
