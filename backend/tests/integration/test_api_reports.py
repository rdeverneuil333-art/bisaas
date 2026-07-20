from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from app.db.models import Interaction


async def _analyst_token(client, seeded_tenant) -> str:
    res = await client.post(
        "/api/v1/auth/login",
        json={"email": seeded_tenant["analyst_email"], "password": "TestPassword123!"},
    )
    assert res.status_code == 200
    return res.json()["access_token"]


async def _create_report(client, token: str, name: str, config: dict) -> str:
    res = await client.post(
        "/api/v1/reports",
        json={"name": name, "config": config},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res.status_code == 200, res.text
    return res.json()["report_id"]


async def _run_report(client, token: str, report_id: str) -> dict:
    res = await client.post(
        f"/api/v1/reports/{report_id}/run",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res.status_code == 200, res.text
    return res.json()


@pytest.mark.anyio
async def test_report_view_endpoint(client, seeded_tenant):
    token = await _analyst_token(client, seeded_tenant)
    report_id = await _create_report(
        client,
        token,
        "View Test",
        {
            "metrics": ["total_interactions"],
            "group_by": "summary",
            "date_range": {
                "date_from": "2026-03-01T00:00:00+00:00",
                "date_to": "2026-03-31T23:59:59+00:00",
            },
            "display_mode": "both",
        },
    )
    res = await client.get(
        f"/api/v1/reports/{report_id}/view",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["report_id"] == report_id
    assert body["name"] == "View Test"
    assert "data" in body
    assert "chart_config" in body
    assert body["config"]["display_mode"] == "both"


@pytest.mark.anyio
async def test_report_chart_line_by_date(client, seeded_tenant, test_db):
    connector_id = seeded_tenant["connector_id"]
    queue_id = seeded_tenant["queue_external_id"]
    base = datetime(2026, 3, 17, 12, 0, tzinfo=timezone.utc)

    for day in range(7):
        started = base + timedelta(days=day)
        test_db.add(
            Interaction(
                tenant_id=tenant_id,
                connector_id=connector_id,
                external_id=f"daily-{day}",
                platform="aircall",
                direction="inbound",
                channel="voice",
                agent_id="agent-daily",
                agent_name="Daily Agent",
                queue_id=queue_id,
                queue_name="Support",
                started_at=started,
                answered_at=started,
                ended_at=started + timedelta(minutes=5),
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
                resolution_status=None,
                fcr=True,
                repeat_contact=False,
                raw_payload={},
            )
        )
    await test_db.commit()

    token = await _analyst_token(client, seeded_tenant)
    config = {
        "metrics": ["total_interactions"],
        "group_by": "date",
        "date_range": {
            "date_from": "2026-03-17T00:00:00+00:00",
            "date_to": "2026-03-24T00:00:00+00:00",
        },
    }
    report_id = await _create_report(client, token, "Daily Volume", config)
    body = await _run_report(client, token, report_id)

    assert "data" in body
    assert isinstance(body["data"], list)
    chart = body["chart_config"]
    assert chart is not None
    assert chart["chart_type"] == "line"
    assert len(chart["data"]) == 7
    assert all("timestamp" in point and "value" in point for point in chart["data"])


@pytest.mark.anyio
async def test_report_chart_bar_by_agent(client, seeded_tenant):
    token = await _analyst_token(client, seeded_tenant)
    config = {
        "metrics": ["avg_handle_time"],
        "group_by": "agent",
        "date_range": {
            "date_from": "2026-03-23T00:00:00+00:00",
            "date_to": "2026-03-24T00:00:00+00:00",
        },
    }
    report_id = await _create_report(client, token, "Agent AHT", config)
    body = await _run_report(client, token, report_id)

    chart = body["chart_config"]
    assert chart["chart_type"] == "bar"
    assert len(chart["data"]) >= 1
    assert all("label" in point and "value" in point for point in chart["data"])


@pytest.mark.anyio
async def test_report_chart_donut_csat_distribution(client, seeded_tenant):
    token = await _analyst_token(client, seeded_tenant)
    config = {
        "metrics": ["csat_distribution"],
        "date_range": {
            "date_from": "2026-03-23T00:00:00+00:00",
            "date_to": "2026-03-24T00:00:00+00:00",
        },
    }
    report_id = await _create_report(client, token, "CSAT Distribution", config)
    body = await _run_report(client, token, report_id)

    chart = body["chart_config"]
    assert chart["chart_type"] == "donut"
    assert len(chart["data"]) == 5
    assert chart["data"][0]["label"] == "1"


@pytest.mark.anyio
async def test_report_table_data_unchanged(client, seeded_tenant):
    token = await _analyst_token(client, seeded_tenant)
    config = {
        "metrics": ["total_interactions", "abandon_rate"],
        "group_by": "agent",
        "date_range": {
            "date_from": "2026-03-23T00:00:00+00:00",
            "date_to": "2026-03-24T00:00:00+00:00",
        },
    }
    report_id = await _create_report(client, token, "Agent Table", config)
    body = await _run_report(client, token, report_id)

    assert len(body["data"]) >= 1
    row = body["data"][0]
    assert "agent_id" in row
    assert "total_interactions" in row
    assert "abandon_rate" in row
