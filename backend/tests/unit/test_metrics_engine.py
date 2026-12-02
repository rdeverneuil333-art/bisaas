from __future__ import annotations

from datetime import datetime, timezone
import uuid

import pytest

from app.db.models import Connector, Interaction, Queue, Tenant
from app.services.metrics_engine import MetricFilters, MetricsEngine


@pytest.mark.asyncio
async def test_metrics_engine_key_metrics(session):
    tenant_id = uuid.uuid4()
    connector_id = uuid.uuid4()
    queue_external_id = "queue-1"

    session.add(
        Tenant(
            tenant_id=tenant_id,
            name="Tenant A",
            slug="tenant-a",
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
            webhook_secret=None,
            is_active=True,
            last_sync_at=None,
            sync_status=None,
            settings={},
        )
    )
    session.add(
        Queue(
            tenant_id=tenant_id,
            connector_id=connector_id,
            external_id=queue_external_id,
            queue_id=queue_external_id,
            name="Support",
            channel="voice",
            sla_target_seconds=20,
            sla_target_percent=80.0,
        )
    )

    base = datetime(2026, 3, 23, tzinfo=timezone.utc)

    # 00:10 (met)
    i1 = Interaction(
        tenant_id=tenant_id,
        connector_id=connector_id,
        external_id="call-1",
        platform="aircall",
        direction="inbound",
        channel="voice",
        agent_id="agent-1",
        agent_name="Agent 1",
        queue_id=queue_external_id,
        queue_name="Support",
        started_at=base.replace(hour=0, minute=10),
        answered_at=base.replace(hour=0, minute=12),
        ended_at=base.replace(hour=0, minute=40),
        duration_seconds=100,
        talk_time_seconds=90,
        hold_time_seconds=0,
        queue_time_seconds=10,
        wrap_time_seconds=0,
        ring_time_seconds=0,
        transfer_count=0,
        transferred=False,
        abandoned=False,
        voicemail=False,
        recording_url=None,
        tags=["tag-a"],
        csat_score=5.0,
        nps_score=10,
        fcr=True,
        repeat_contact=False,
        raw_payload={},
    )
    # 00:40 (breached)
    i2 = Interaction(
        tenant_id=tenant_id,
        connector_id=connector_id,
        external_id="call-2",
        platform="aircall",
        direction="inbound",
        channel="voice",
        agent_id="agent-1",
        agent_name="Agent 1",
        queue_id=queue_external_id,
        queue_name="Support",
        started_at=base.replace(hour=0, minute=40),
        answered_at=base.replace(hour=0, minute=45),
        ended_at=base.replace(hour=0, minute=55),
        duration_seconds=200,
        talk_time_seconds=180,
        hold_time_seconds=0,
        queue_time_seconds=30,
        wrap_time_seconds=0,
        ring_time_seconds=0,
        transfer_count=0,
        transferred=False,
        abandoned=False,
        voicemail=False,
        recording_url=None,
        tags=[],
        csat_score=4.0,
        nps_score=4,
        fcr=False,
        repeat_contact=False,
        raw_payload={},
    )
    # 01:05 (abandoned, met)
    i3 = Interaction(
        tenant_id=tenant_id,
        connector_id=connector_id,
        external_id="call-3",
        platform="aircall",
        direction="inbound",
        channel="voice",
        agent_id="agent-2",
        agent_name="Agent 2",
        queue_id=queue_external_id,
        queue_name="Support",
        started_at=base.replace(hour=1, minute=5),
        answered_at=base.replace(hour=1, minute=7),
        ended_at=base.replace(hour=1, minute=30),
        duration_seconds=500,
        talk_time_seconds=450,
        hold_time_seconds=0,
        queue_time_seconds=5,
        wrap_time_seconds=0,
        ring_time_seconds=0,
        transfer_count=0,
        transferred=False,
        abandoned=True,
        voicemail=False,
        recording_url=None,
        tags=[],
        csat_score=None,
        nps_score=9,
        fcr=False,
        repeat_contact=False,
        raw_payload={},
    )
    # 01:20 (met)
    i4 = Interaction(
        tenant_id=tenant_id,
        connector_id=connector_id,
        external_id="call-4",
        platform="aircall",
        direction="inbound",
        channel="voice",
        agent_id="agent-1",
        agent_name="Agent 1",
        queue_id=queue_external_id,
        queue_name="Support",
        started_at=base.replace(hour=1, minute=20),
        answered_at=base.replace(hour=1, minute=22),
        ended_at=base.replace(hour=1, minute=40),
        duration_seconds=300,
        talk_time_seconds=270,
        hold_time_seconds=0,
        queue_time_seconds=20,
        wrap_time_seconds=0,
        ring_time_seconds=0,
        transfer_count=0,
        transferred=False,
        abandoned=False,
        voicemail=False,
        recording_url=None,
        tags=[],
        csat_score=None,
        nps_score=7,
        fcr=False,
        repeat_contact=False,
        raw_payload={},
    )
    # 02:01 (completed, not answered; contributes to fcr_rate)
    i5 = Interaction(
        tenant_id=tenant_id,
        connector_id=connector_id,
        external_id="call-5",
        platform="aircall",
        direction="inbound",
        channel="voice",
        agent_id="agent-3",
        agent_name="Agent 3",
        queue_id=queue_external_id,
        queue_name="Support",
        started_at=base.replace(hour=2, minute=1),
        answered_at=None,
        ended_at=base.replace(hour=2, minute=5),
        duration_seconds=400,
        talk_time_seconds=360,
        hold_time_seconds=0,
        queue_time_seconds=None,
        wrap_time_seconds=0,
        ring_time_seconds=0,
        transfer_count=0,
        transferred=False,
        abandoned=False,
        voicemail=False,
        recording_url=None,
        tags=[],
        csat_score=None,
        nps_score=6,
        fcr=True,
        repeat_contact=False,
        raw_payload={},
    )

    session.add_all([i1, i2, i3, i4, i5])
    await session.commit()

    engine = MetricsEngine(session)
    filters = MetricFilters(date_from=base, date_to=datetime(2026, 3, 24, tzinfo=timezone.utc))

    assert await engine.compute("total_interactions", tenant_id, filters) == 5.0
    assert await engine.compute("calls_offered", tenant_id, filters) == 5.0
    # The only abandon waited 5 s, within the 10 s short-abandon threshold: excluded (Rob, 2026-12-02).
    assert await engine.compute("abandon_rate", tenant_id, filters) == 0.0
    assert await engine.compute("avg_handle_time", tenant_id, filters) == 225.0
    assert await engine.compute("service_level", tenant_id, filters) == 75.0
    assert await engine.compute("fcr_rate", tenant_id, filters) == 50.0
    assert await engine.compute("nps_score", tenant_id, filters) == 0.0

    volume_trend = await engine.compute("volume_trend", tenant_id, MetricFilters(date_from=base, date_to=datetime(2026, 3, 24, tzinfo=timezone.utc), group_by="hour"))
    assert volume_trend["interval"] == "hour"
    assert volume_trend["buckets"] == [
        {"key": "2026-03-23T00:00:00", "value": 2},
        {"key": "2026-03-23T01:00:00", "value": 2},
        {"key": "2026-03-23T02:00:00", "value": 1},
    ]

    volume_heatmap = await engine.compute("volume_heatmap", tenant_id, MetricFilters(date_from=base, date_to=datetime(2026, 3, 24, tzinfo=timezone.utc)))
    assert volume_heatmap["day_of_week"] == list(range(7))
    assert volume_heatmap["hour_of_day"] == list(range(24))
    assert volume_heatmap["values"][1][0] == 2
    assert volume_heatmap["values"][1][1] == 2
    assert volume_heatmap["values"][1][2] == 1

    assert await engine.compute("voicemail_rate", tenant_id, filters) == 0.0
    assert await engine.compute("unique_agent_count", tenant_id, filters) == 3.0
    channel_dist = await engine.compute("channel_distribution", tenant_id, filters)
    assert any(item["label"] == "Voice" for item in channel_dist)

    handle_dist = await engine.compute("handle_time_distribution", tenant_id, filters)
    assert handle_dist["buckets"] == ["<2m", "2-5m", "5-10m", "10-20m", ">20m"]
    assert sum(handle_dist["values"]) == 4

