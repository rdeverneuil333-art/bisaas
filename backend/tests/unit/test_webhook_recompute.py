from __future__ import annotations

import uuid
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.services.webhook_recompute import build_new_interaction_event_payload, recompute_tenant_live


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
