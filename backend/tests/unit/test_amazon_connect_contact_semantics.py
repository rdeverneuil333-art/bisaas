"""Amazon Connect contact record semantics (metric audit, 2026-12-01).

Payloads follow the AWS contact record data model: for INBOUND, ConnectedToSystemTimestamp
equals InitiationTimestamp; an agent connection is Agent.ConnectedToAgentTimestamp;
CUSTOMER_DISCONNECT is set whenever the customer hangs up; each transfer creates a new
contact with InitiationMethod TRANSFER, PreviousContactId and InitialContactId.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import select

from app.db.models import Connector as ConnectorModel, Interaction, Tenant
from app.services.metrics_engine import MetricFilters, MetricsEngine
from connectors.amazon_connect import AmazonConnectConnector

T0 = datetime(2026, 12, 1, 9, 0, tzinfo=timezone.utc)
QUEUE = {"ARN": "arn:aws:connect:eu-west-2:1:instance/i/queue/q1", "Name": "Sales"}


def iso(at: datetime) -> str:
    return at.strftime("%Y-%m-%dT%H:%M:%SZ")


def record(
    contact_id: str,
    *,
    method: str = "INBOUND",
    channel: str = "VOICE",
    start: datetime = T0,
    queue_seconds: int | None = 8,
    agent: str | None = "alice",
    talk: int = 300,
    hold: int = 0,
    acw: int = 60,
    end_after: int = 310,
    reason: str = "CUSTOMER_DISCONNECT",
    customer_answered: bool = True,
    event: str = "ContactDisconnected",
    **extra,
) -> dict:
    contact: dict = {
        "ContactId": contact_id,
        "InitiationMethod": method,
        "Channel": channel,
        "InitiationTimestamp": iso(start),
        "DisconnectTimestamp": iso(start + timedelta(seconds=end_after)),
        "DisconnectReason": reason,
    }
    if method == "INBOUND":
        contact["ConnectedToSystemTimestamp"] = iso(start)
    elif customer_answered:
        contact["ConnectedToSystemTimestamp"] = iso(start + timedelta(seconds=5))
    if queue_seconds is not None:
        contact["Queue"] = {
            **QUEUE,
            "EnqueueTimestamp": iso(start + timedelta(seconds=2)),
            "DequeueTimestamp": iso(start + timedelta(seconds=2 + queue_seconds)),
            "Duration": queue_seconds,
        }
    if agent:
        connected = start + timedelta(seconds=2 + (queue_seconds or 0))
        contact["Agent"] = {
            "Username": agent,
            "ARN": f"arn:aws:connect:eu-west-2:1:instance/i/agent/{agent}",
            "ConnectedToAgentTimestamp": iso(connected),
            "AgentInteractionDuration": talk,
            "CustomerHoldDuration": hold,
            "AfterContactWorkDuration": acw,
        }
    contact.update(extra)
    return {"event": event, "payload": contact}


@pytest.fixture
async def ac(session):
    tenant_id, connector_id = uuid.uuid4(), uuid.uuid4()
    session.add(Tenant(tenant_id=tenant_id, name="T", slug=f"t-{tenant_id}", plan_tier="starter", is_active=True, settings={}))
    await session.flush()
    session.add(ConnectorModel(connector_id=connector_id, tenant_id=tenant_id, platform="amazon_connect", credentials={}, settings={}))
    await session.flush()
    return AmazonConnectConnector(connector_id=connector_id, tenant_id=tenant_id, credentials={})


async def save(session, ac, raw):
    return await ac.save_interaction(session, ac.normalise_interaction(raw))


async def row(session, contact_id) -> Interaction:
    stmt = select(Interaction).where(Interaction.external_id == contact_id).execution_options(populate_existing=True)
    return (await session.execute(stmt)).scalar_one()


def test_answered_inbound_call_where_customer_hangs_up_is_not_abandoned():
    ac = AmazonConnectConnector(connector_id=uuid.uuid4(), tenant_id=uuid.uuid4(), credentials={})
    n = ac.normalise_interaction(record("A1"))
    assert n.direction == "inbound"
    assert n.abandoned is False
    assert n.answered_at == T0 + timedelta(seconds=10)  # ConnectedToAgentTimestamp, not arrival
    assert n.talk_time_seconds == 300 and n.wrap_time_seconds == 60 and n.queue_time_seconds == 8


def test_inbound_call_abandoned_in_queue():
    ac = AmazonConnectConnector(connector_id=uuid.uuid4(), tenant_id=uuid.uuid4(), credentials={})
    n = ac.normalise_interaction(record("B1", agent=None, queue_seconds=45, end_after=50))
    assert n.abandoned is True
    assert n.answered_at is None
    assert n.queue_time_seconds == 45


def test_inbound_call_ended_in_ivr_without_queue_is_not_abandoned():
    ac = AmazonConnectConnector(connector_id=uuid.uuid4(), tenant_id=uuid.uuid4(), credentials={})
    n = ac.normalise_interaction(record("IVR", agent=None, queue_seconds=None, end_after=40))
    assert n.abandoned is False and n.answered_at is None


def test_contact_handed_on_by_queue_transfer_is_not_abandoned():
    ac = AmazonConnectConnector(connector_id=uuid.uuid4(), tenant_id=uuid.uuid4(), credentials={})
    n = ac.normalise_interaction(record("Q1", agent=None, queue_seconds=30, end_after=32, NextContactId="Q2"))
    assert n.abandoned is False and n.handed_off is True


@pytest.mark.parametrize(
    "method,channel,expected",
    [
        ("INBOUND", "VOICE", "inbound"),
        ("OUTBOUND", "VOICE", "outbound"),
        ("API", "VOICE", "outbound"),  # StartOutboundVoiceContact
        ("API", "CHAT", "inbound"),  # StartChatContact
        ("EXTERNAL_OUTBOUND", "VOICE", "outbound"),
        ("CAMPAIGN_PREVIEW", "VOICE", "outbound"),
    ],
)
def test_direction_from_initiation_method(method, channel, expected):
    ac = AmazonConnectConnector(connector_id=uuid.uuid4(), tenant_id=uuid.uuid4(), credentials={})
    assert ac.normalise_interaction(record("X", method=method, channel=channel)).direction == expected


def test_manual_outbound_no_answer_rule():
    ac = AmazonConnectConnector(connector_id=uuid.uuid4(), tenant_id=uuid.uuid4(), credentials={})
    unanswered = ac.normalise_interaction(
        record("E1", method="OUTBOUND", queue_seconds=None, customer_answered=False, talk=0, end_after=40, reason="TELECOM_UNANSWERED")
    )
    answered = ac.normalise_interaction(record("E2", method="OUTBOUND", queue_seconds=None, talk=200, end_after=210))
    assert unanswered.abandoned is True and unanswered.answered_at is None
    assert answered.abandoned is False and answered.answered_at == T0 + timedelta(seconds=5)


def test_monitor_and_disconnect_flow_contacts_are_ignored():
    ac = AmazonConnectConnector(connector_id=uuid.uuid4(), tenant_id=uuid.uuid4(), credentials={})
    assert ac.normalise_interaction(record("M1", method="MONITOR")).ignored is True
    assert ac.normalise_interaction(record("D9", method="DISCONNECT")).ignored is True


def test_progress_event_carries_no_outcome():
    ac = AmazonConnectConnector(connector_id=uuid.uuid4(), tenant_id=uuid.uuid4(), credentials={})
    n = ac.normalise_interaction(record("P1", agent=None, event="ContactConnected"))
    assert n.abandoned is None and n.ended_at is None and n.is_final is False


@pytest.mark.parametrize("order", ["parent_first", "transfer_first"])
async def test_transfer_chain_is_reconciled_in_any_order(session, ac, order):
    parent = record("D1", agent="alice", talk=60, end_after=70, reason="AGENT_DISCONNECT", NextContactId="D2")
    leg = record(
        "D2",
        method="TRANSFER",
        start=T0 + timedelta(seconds=60),
        agent="bob",
        talk=120,
        end_after=130,
        reason="CUSTOMER_DISCONNECT",
        PreviousContactId="D1",
        InitialContactId="D1",
    )
    for raw in ([parent, leg] if order == "parent_first" else [leg, parent]):
        await save(session, ac, raw)
    d1, d2 = await row(session, "D1"), await row(session, "D2")
    assert d1.transferred is True and d1.transfer_count == 1 and d1.is_transfer_leg is False
    assert d2.is_transfer_leg is True and d2.direction == "inbound"
    assert d1.abandoned is False and d2.abandoned is False


async def test_callback_contact_continues_the_inbound_call(session, ac):
    await save(session, ac, record("C0", agent=None, queue_seconds=20, end_after=25, NextContactId="C1"))
    await save(
        session,
        ac,
        record("C1", method="CALLBACK", start=T0 + timedelta(minutes=5), PreviousContactId="C0", InitialContactId="C0"),
    )
    c0, c1 = await row(session, "C0"), await row(session, "C1")
    assert c0.abandoned is False  # handed on to the callback
    assert c1.is_transfer_leg is True and c1.direction == "inbound" and c1.answered_at is not None


async def test_older_copy_of_a_contact_record_does_not_overwrite_newer(session, ac):
    newer = record("U1", LastUpdateTimestamp=iso(T0 + timedelta(minutes=10)), Attributes={"disposition": "Sale"})
    older = record("U1", LastUpdateTimestamp=iso(T0 + timedelta(minutes=6)), Attributes={"disposition": "Callback"})
    await save(session, ac, newer)
    await save(session, ac, older)
    assert (await row(session, "U1")).disposition_name == "Sale"


async def test_monitor_contact_is_not_saved(session, ac):
    assert await save(session, ac, record("M1", method="MONITOR")) is None
    assert (await session.execute(select(Interaction))).scalars().all() == []


async def test_metrics_on_real_contact_records(session, ac):
    """The audit's case A/B: one answered call (customer hangs up) and one queue abandon."""
    await save(session, ac, record("A1", queue_seconds=8, talk=300, acw=60, end_after=310))
    await save(session, ac, record("B1", start=T0 + timedelta(minutes=10), agent=None, queue_seconds=45, end_after=50))
    engine = MetricsEngine(session)
    f = MetricFilters(date_from=T0 - timedelta(hours=1), date_to=T0 + timedelta(hours=1))
    tid = ac.tenant_id
    assert await engine.compute("abandoned_count", tid, f) == 1.0
    assert await engine.compute("completed_count", tid, f) == 1.0
    assert await engine.compute("avg_handle_time", tid, f) == 360.0
    assert await engine.compute("calls_answered", tid, f) == 1.0
    assert await engine.compute("unanswered_count", tid, f) == 1.0
    assert await engine.compute("avg_speed_of_answer", tid, f) == 8.0


async def test_reprocess_rederives_rows_saved_with_old_semantics(session, ac):
    from app.services.reprocess_contacts import reprocess_amazon_connect

    raw = record("R1")  # answered, customer hung up
    session.add(
        Interaction(
            tenant_id=ac.tenant_id,
            connector_id=ac.connector_id,
            external_id="R1",
            platform="amazon_connect",
            direction="inbound",
            channel="voice",
            started_at=T0,
            answered_at=T0,  # old: ConnectedToSystemTimestamp
            ended_at=T0 + timedelta(seconds=310),
            abandoned=True,  # old: CUSTOMER_DISCONNECT
            raw_payload=raw,
        )
    )
    session.add(
        Interaction(
            tenant_id=ac.tenant_id,
            connector_id=ac.connector_id,
            external_id="M1",
            platform="amazon_connect",
            direction="outbound",
            channel="voice",
            started_at=T0,
            raw_payload=record("M1", method="MONITOR"),
        )
    )
    await session.flush()
    result = await reprocess_amazon_connect(session, ac.tenant_id)
    assert result.updated == 2 and result.failed == 0
    r1 = await row(session, "R1")
    assert r1.abandoned is False and r1.answered_at.replace(tzinfo=timezone.utc) == T0 + timedelta(seconds=10)
    assert (await session.execute(select(Interaction).where(Interaction.external_id == "M1"))).scalar_one_or_none() is None


def test_filtered_dashboard_widget_is_not_overlaid_with_tenant_live_value():
    """Audit P2-5: the live snapshot is tenant-wide, so a filtered widget gets no realtime key."""
    from datetime import datetime, timezone

    from app.services.dashboard_service import build_widget
    from app.services.metrics_engine import MetricFilters

    now = datetime.now(timezone.utc)
    assert build_widget("service_level", 90.0)["realtime_key"] == "sla_today"
    assert build_widget("service_level", 90.0, MetricFilters(date_from=now, date_to=now))["realtime_key"] == "sla_today"
    filtered = MetricFilters(date_from=now, date_to=now, queue_ids=["q1"])
    assert build_widget("service_level", 90.0, filtered)["realtime_key"] is None
