from __future__ import annotations

import hashlib
import hmac
import json
import uuid
from datetime import datetime, timezone

import pytest
import responses
from sqlalchemy import func, select

from connectors.aircall import AircallConnector
from app.db.models import Agent, Connector as ConnectorModel, Disposition, Interaction, Queue, Tenant


def test_aircall_signature_verification_rejects_tampered_payload():
    tenant_id = uuid.uuid4()
    connector_id = uuid.uuid4()
    connector = AircallConnector(
        connector_id=connector_id,
        tenant_id=tenant_id,
        credentials={"webhook_token": "supersecret", "api_key": "apikey"},
        settings={},
    )

    payload = {"event": "call.ended", "payload": {"id": "call-1"}}
    payload_bytes = json.dumps(payload, separators=(",", ":")).encode("utf-8")
    signature = hmac.new(b"supersecret", payload_bytes, hashlib.sha256).hexdigest()

    assert connector.verify_webhook_signature(payload_bytes, signature) is True

    tampered_bytes = payload_bytes.replace(b'"call-1"', b'"call-2"')
    assert connector.verify_webhook_signature(tampered_bytes, signature) is False


def test_aircall_field_mapping_call_ended_event():
    tenant_id = uuid.uuid4()
    connector_id = uuid.uuid4()
    connector = AircallConnector(
        connector_id=connector_id,
        tenant_id=tenant_id,
        credentials={"webhook_token": "supersecret", "api_key": "apikey"},
        settings={},
    )

    event = {
        "event": "call.ended",
        "payload": {
            "id": "call-123",
            "direction": "inbound",
            "user": {"id": "agent-10", "name": "Alice"},
            "team": {"id": "queue-20", "name": "Support"},
            "started_at": 1711161600,
            "answered_at": 1711161660,
            "ended_at": 1711161900,
            "duration": 300,
            "talking_time": 240,
            "waiting_time": 30,
            "recording": "https://example.com/rec.mp3",
            "tags": ["billing", "priority"],
            "missed": False,
            "voicemail": False,
        },
    }

    interaction = connector.normalise_interaction(event)

    assert interaction.external_id == "call-123"
    assert interaction.platform == "aircall"
    assert interaction.direction == "inbound"
    assert interaction.channel == "voice"
    assert interaction.agent_id == "agent-10"
    assert interaction.agent_name == "Alice"
    assert interaction.queue_id == "queue-20"
    assert interaction.queue_name == "Support"

    assert interaction.started_at == datetime.fromtimestamp(1711161600, tz=timezone.utc)
    assert interaction.answered_at == datetime.fromtimestamp(1711161660, tz=timezone.utc)
    assert interaction.ended_at == datetime.fromtimestamp(1711161900, tz=timezone.utc)

    assert interaction.duration_seconds == 300
    assert interaction.talk_time_seconds == 240
    assert interaction.queue_time_seconds == 30
    assert interaction.recording_url == "https://example.com/rec.mp3"
    assert interaction.tags == ["billing", "priority"]
    assert interaction.abandoned is False
    assert interaction.voicemail is False


@pytest.mark.asyncio
@responses.activate
async def test_aircall_sync_agents_upserts_using_responses_mock(session):
    tenant_id = uuid.uuid4()
    connector_id = uuid.uuid4()

    # Minimal connector-less DB state for the agent upsert to work.
    # We insert Tenant + Connector, then run sync_agents which writes Agent rows.
    session.add(Tenant(tenant_id=tenant_id, name="T", slug="t", plan_tier="starter", is_active=True, settings={}))
    session.add(
        ConnectorModel(
            connector_id=connector_id,
            tenant_id=tenant_id,
            platform="aircall",
            display_name="Aircall",
            credentials={"encrypted": "token"},
            webhook_secret=None,
            is_active=True,
            last_sync_at=None,
            sync_status=None,
            settings={},
        )
    )
    await session.commit()

    connector = AircallConnector(
        connector_id=connector_id,
        tenant_id=tenant_id,
        credentials={"webhook_token": "supersecret", "api_key": "apikey"},
        settings={},
    )

    responses.add(
        responses.GET,
        "https://api.aircall.io/v1/users",
        json={
            "users": [
                {"id": "agent-1", "name": "Alice", "email": "alice@example.com", "team": {"id": "queue-1", "name": "Support"}}
            ]
        },
        status=200,
        match=[
            responses.matchers.query_param_matcher({"per_page": "50", "page": "1"})
        ],
    )

    # sync_agents also syncs queues (/teams) and dispositions (/tags).
    responses.add(
        responses.GET,
        "https://api.aircall.io/v1/teams",
        json={"teams": [{"id": "queue-1", "name": "Support"}]},
        status=200,
        match=[responses.matchers.query_param_matcher({"per_page": "50", "page": "1"})],
    )
    responses.add(
        responses.GET,
        "https://api.aircall.io/v1/tags",
        json={"tags": [{"id": "tag-1", "name": "Resolved"}]},
        status=200,
        match=[responses.matchers.query_param_matcher({"per_page": "50", "page": "1"})],
    )

    await connector.sync_agents(session)
    await session.commit()

    for model, external_id in ((Agent, "agent-1"), (Queue, "queue-1"), (Disposition, "tag-1")):
        res = await session.execute(
            select(func.count())
            .select_from(model)
            .where(
                model.tenant_id == tenant_id,
                model.external_id == external_id,
                model.connector_id == connector_id,
            )
        )
        assert res.scalar_one() == 1, model.__name__
