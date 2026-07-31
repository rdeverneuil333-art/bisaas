from __future__ import annotations

import uuid
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.services.webhook_recompute import (
    _agent_status_counts,
    _build_team_queue_breakdown,
    _realtime_service_level_percent,
    build_new_interaction_event_payload,
    recompute_tenant_live,
)


def test_build_new_interaction_event_payload():
    interaction = SimpleNamespace(
        agent_name="Agent 1",
        queue_name="Support",
        channel="voice",
        direction="inbound",
        duration_seconds=120,
        abandoned=False,
        started_at=datetime(2026, 3, 23, 10, 0, tzinfo=timezone.utc),
    )
    payload = build_new_interaction_event_payload("abc-123", interaction)
    assert payload["interaction_id"] == "abc-123"
    assert payload["agent_name"] == "Agent 1"
    assert payload["queue_name"] == "Support"
    assert payload["channel"] == "voice"
    assert payload["started_at"] == "2026-03-23T10:00:00+00:00"


def test_agent_status_counts_are_mutually_exclusive():
    presence = [
        {"status": "available"},
        {"status": "available"},
        {"status": "on_call"},
        {"status": "on_call"},
        {"status": "on_call"},
        {"status": "acw"},
        {"status": "acw"},
    ]
    counts = _agent_status_counts(presence)
    assert counts == {"available": 2, "on_call": 3, "acw": 2}
    assert sum(counts.values()) == len(presence)


def test_realtime_service_level_percent_never_exceeds_100():
    assert _realtime_service_level_percent(35, 30, 7) == 100.0
    assert _realtime_service_level_percent(22, 30, 7) == 95.7
    assert _realtime_service_level_percent(0, 0, 0) == 0.0


@pytest.mark.anyio
async def test_recompute_tenant_live_publishes_new_interaction():
    tenant_id = uuid.uuid4()
    new_interaction = {"interaction_id": "abc-123", "agent_name": "Agent 1"}
    published: list[tuple[str, dict]] = []

    mock_session = MagicMock()
    mock_session.__aenter__ = AsyncMock(return_value=mock_session)
    mock_session.__aexit__ = AsyncMock(return_value=None)
    mock_session.execute = AsyncMock()
    mock_session.commit = AsyncMock()

    mock_session_factory = MagicMock(return_value=mock_session)
    mock_redis = AsyncMock()
    mock_redis.close = AsyncMock()

    mock_realtime = MagicMock()

    async def capture_publish(_tenant_id, event_type, payload):
        published.append((event_type, payload))

    mock_realtime.publish_update = AsyncMock(side_effect=capture_publish)
    mock_realtime.set_live_snapshot = AsyncMock()

    with patch("app.services.webhook_recompute.get_settings"), patch(
        "app.services.webhook_recompute.create_engine_from_settings"
    ), patch(
        "app.services.webhook_recompute.create_session_factory", return_value=mock_session_factory
    ), patch(
        "app.services.webhook_recompute.create_redis_from_settings", return_value=mock_redis
    ), patch(
        "app.services.webhook_recompute.RealtimeService", return_value=mock_realtime
    ), patch(
        "app.services.webhook_recompute._tenant_day_bounds",
        new=AsyncMock(
            return_value=(
                datetime(2026, 3, 23, tzinfo=timezone.utc),
                datetime(2026, 3, 23, 23, 59, tzinfo=timezone.utc),
            )
        ),
    ), patch(
        "app.services.webhook_recompute._build_live_snapshot",
        new=AsyncMock(return_value={"kpis": {"total_today": 1.0}, "queues": [], "feed": []}),
    ):
        await recompute_tenant_live(tenant_id, new_interaction=new_interaction)

    event_types = [event for event, _payload in published]
    assert "snapshot" in event_types
    assert "kpi_update" in event_types
    assert "new_interaction" in event_types
    assert ("new_interaction", new_interaction) in published


@pytest.mark.anyio
async def test_team_queue_breakdown_splits_waiting_and_on_call(session):
    from datetime import timedelta

    from app.db.models import Connector, Interaction, Tenant

    tenant_id = uuid.uuid4()
    connector_id = uuid.uuid4()
    now = datetime.now(timezone.utc)
    date_from = now.replace(hour=0, minute=0, second=0, microsecond=0)
    date_to = date_from + timedelta(days=1)

    session.add(
        Tenant(
            tenant_id=tenant_id,
            name="Tenant",
            slug="tenant",
            plan_tier="starter",
            is_active=True,
            settings={},
        )
    )
    session.add(
        Connector(
            connector_id=connector_id,
            tenant_id=tenant_id,
            platform="aircall",
            display_name="Aircall",
            credentials={},
            is_active=True,
            settings={},
        )
    )
    session.add_all(
        [
            Interaction(
                tenant_id=tenant_id,
                connector_id=connector_id,
                external_id="wait-1",
                platform="aircall",
                direction="inbound",
                channel="voice",
                team_name="Team A",
                started_at=now,
                ended_at=None,
                answered_at=None,
                abandoned=False,
                duration_seconds=0,
                raw_payload={},
            ),
            Interaction(
                tenant_id=tenant_id,
                connector_id=connector_id,
                external_id="call-1",
                platform="aircall",
                direction="inbound",
                channel="voice",
                team_name="Team A",
                started_at=now,
                ended_at=None,
                answered_at=now - timedelta(seconds=30),
                abandoned=False,
                duration_seconds=0,
                raw_payload={},
            ),
        ]
    )
    await session.commit()

    rows = await _build_team_queue_breakdown(session, tenant_id, date_from, date_to)
    team_a = next(row for row in rows if row["team_name"] == "Team A")
    assert team_a["queued"] == 1
    assert team_a["bridged"] == 1
