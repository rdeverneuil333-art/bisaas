from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from app.db.models import Interaction


@pytest.mark.anyio
async def test_metrics_summary_exact_values(client, seeded_tenant):
    # Login as analyst.
    res = await client.post(
        "/api/v1/auth/login",
        json={"email": seeded_tenant["analyst_email"], "password": "TestPassword123!"},
    )
    assert res.status_code == 200
    access_token = res.json()["access_token"]

    res2 = await client.get(
        "/api/v1/metrics/summary",
        params={
            "date_from": "2026-03-23T00:00:00+00:00",
            "date_to": "2026-03-24T00:00:00+00:00",
        },
        headers={"Authorization": f"Bearer {access_token}"},
    )
    assert res2.status_code == 200
    data = res2.json()
    kpis = data["kpis"]

    assert float(kpis["total_interactions"]) == 5.0
    # The only abandon waited 5 s, within the 10 s short-abandon threshold: excluded (Rob, 2026-12-02).
    assert float(kpis["abandon_rate"]) == 0.0
    assert float(kpis["avg_handle_time"]) == 225.0
    assert float(kpis["service_level"]) == 75.0
    assert float(kpis["csat_avg"]) == 4.5
    assert float(kpis["fcr_rate"]) == 50.0
    assert float(kpis["avg_speed_of_answer"]) == 16.25
    assert float(kpis["completed_count"]) == 4.0
    assert float(kpis["transfer_rate"]) == 0.0
    assert float(kpis["repeat_contact_rate"]) == 0.0


@pytest.mark.anyio
async def test_metrics_dispositions_distribution(client, seeded_tenant, test_db):
    tenant_id = seeded_tenant["tenant_id"]
    connector_id = seeded_tenant["connector_id"]
    queue_id = seeded_tenant["queue_external_id"]
    base = datetime(2026, 4, 1, 10, 0, tzinfo=timezone.utc)

    disposition_counts = {
        "Resolved": 5,
        "Callback Scheduled": 3,
        "Escalated": 2,
    }
    idx = 0
    for name, count in disposition_counts.items():
        for _ in range(count):
            started = base + timedelta(minutes=idx)
            test_db.add(
                Interaction(
                    tenant_id=tenant_id,
                    connector_id=connector_id,
                    external_id=f"disp-{idx}",
                    platform="aircall",
                    direction="inbound",
                    channel="voice",
                    agent_id="agent-disp",
                    agent_name="Disp Agent",
                    queue_id=queue_id,
                    queue_name="Support",
                    started_at=started,
                    answered_at=started,
                    ended_at=started + timedelta(minutes=4),
                    duration_seconds=120,
                    talk_time_seconds=100,
                    hold_time_seconds=0,
                    queue_time_seconds=10,
                    wrap_time_seconds=0,
                    ring_time_seconds=0,
                    transfer_count=0,
                    transferred=False,
                    abandoned=False,
                    voicemail=False,
                    recording_url=None,
                    tags=[],
                    csat_score=4.0,
                    nps_score=8,
                    disposition_name=name,
                    resolution_status=None,
                    fcr=True,
                    repeat_contact=False,
                    raw_payload={},
                )
            )
            idx += 1
    await test_db.commit()

    res = await client.post(
        "/api/v1/auth/login",
        json={"email": seeded_tenant["analyst_email"], "password": "TestPassword123!"},
    )
    assert res.status_code == 200
    token = res.json()["access_token"]

    res2 = await client.get(
        "/api/v1/metrics/dispositions",
        params={
            "date_from": "2026-04-01T00:00:00+00:00",
            "date_to": "2026-04-02T00:00:00+00:00",
        },
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res2.status_code == 200, res2.text
    body = res2.json()
    assert "items" in body
    items = body["items"]
    assert len(items) == 3
    assert items[0]["disposition_name"] == "Resolved"
    assert items[0]["count"] == 5
    pct_sum = sum(float(i["pct"]) for i in items)
    assert abs(pct_sum - 100.0) <= 0.2


@pytest.mark.anyio
async def test_metrics_cx_includes_repeat_contact_analysis(client, seeded_tenant):
    res = await client.post(
        "/api/v1/auth/login",
        json={"email": seeded_tenant["analyst_email"], "password": "TestPassword123!"},
    )
    assert res.status_code == 200
    token = res.json()["access_token"]

    res2 = await client.get(
        "/api/v1/metrics/cx",
        params={
            "date_from": "2026-03-23T00:00:00+00:00",
            "date_to": "2026-03-24T00:00:00+00:00",
        },
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res2.status_code == 200, res2.text
    body = res2.json()
    assert "repeat_contact_count" in body
    assert "repeat_contact_rate" in body
    assert "repeat_by_queue" in body
    assert "repeat_by_channel" in body
    assert isinstance(body["repeat_by_queue"], list)
    assert isinstance(body["repeat_by_channel"], list)

    trend_res = await client.get(
        "/api/v1/metrics/trend",
        params={
            "metric": "repeat_contact",
            "interval": "day",
            "date_from": "2026-03-23T00:00:00+00:00",
            "date_to": "2026-03-24T00:00:00+00:00",
        },
        headers={"Authorization": f"Bearer {token}"},
    )
    assert trend_res.status_code == 200, trend_res.text
    assert isinstance(trend_res.json(), list)


@pytest.mark.anyio
async def test_metrics_volume_trend_30min_grouped_by_queue(client, seeded_tenant):
    res = await client.post(
        "/api/v1/auth/login",
        json={"email": seeded_tenant["analyst_email"], "password": "TestPassword123!"},
    )
    assert res.status_code == 200
    token = res.json()["access_token"]

    trend_res = await client.get(
        "/api/v1/metrics/trend",
        params={
            "metric": "volume",
            "interval": "30min",
            "group_by": "queue",
            "date_from": "2026-03-23T00:00:00+00:00",
            "date_to": "2026-03-24T00:00:00+00:00",
        },
        headers={"Authorization": f"Bearer {token}"},
    )
    assert trend_res.status_code == 200, trend_res.text
    rows = trend_res.json()
    assert isinstance(rows, list)


@pytest.mark.anyio
async def test_metrics_volume_trend_day_grouped_by_queue(client, seeded_tenant):
    res = await client.post(
        "/api/v1/auth/login",
        json={"email": seeded_tenant["analyst_email"], "password": "TestPassword123!"},
    )
    assert res.status_code == 200
    token = res.json()["access_token"]

    trend_res = await client.get(
        "/api/v1/metrics/trend",
        params={
            "metric": "volume",
            "interval": "day",
            "group_by": "queue",
            "date_from": "2026-03-23T00:00:00+00:00",
            "date_to": "2026-03-24T00:00:00+00:00",
        },
        headers={"Authorization": f"Bearer {token}"},
    )
    assert trend_res.status_code == 200, trend_res.text
    rows = trend_res.json()
    assert isinstance(rows, list)
    assert len(rows) >= 1
    assert all("series" in row for row in rows)


@pytest.mark.anyio
async def test_metrics_queues_respects_queue_ids_filter(client, seeded_tenant):
    res = await client.post(
        "/api/v1/auth/login",
        json={"email": seeded_tenant["analyst_email"], "password": "TestPassword123!"},
    )
    assert res.status_code == 200
    token = res.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    params = {
        "date_from": "2026-03-23T00:00:00+00:00",
        "date_to": "2026-03-24T00:00:00+00:00",
    }

    all_queues = await client.get("/api/v1/metrics/queues", params=params, headers=headers)
    assert all_queues.status_code == 200
    assert len(all_queues.json()) >= 1

    filtered = await client.get(
        "/api/v1/metrics/queues",
        params={**params, "queue_ids": ["nonexistent-queue"]},
        headers=headers,
    )
    assert filtered.status_code == 200
    assert filtered.json() == []

    known_id = all_queues.json()[0]["queue_id"]
    single = await client.get(
        "/api/v1/metrics/queues",
        params={**params, "queue_ids": [known_id]},
        headers=headers,
    )
    assert single.status_code == 200
    rows = single.json()
    assert len(rows) == 1
    assert rows[0]["queue_id"] == known_id

