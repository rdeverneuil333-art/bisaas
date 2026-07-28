from __future__ import annotations

import json
import uuid
from datetime import datetime, timedelta, timezone

import pytest

from app.core.security import hash_password
from app.db.models import Agent, BusinessUnit, Interaction, User


async def _analyst_token(client, seeded_tenant) -> str:
    res = await client.post(
        "/api/v1/auth/login",
        json={"email": seeded_tenant["analyst_email"], "password": "TestPassword123!"},
    )
    assert res.status_code == 200
    return res.json()["access_token"]


async def _viewer_token(client, seeded_tenant) -> str:
    res = await client.post(
        "/api/v1/auth/login",
        json={"email": seeded_tenant["viewer_email"], "password": "TestPassword123!"},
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
async def test_report_group_by_team_uses_agent_team(client, seeded_tenant, test_db):
    tenant_id = seeded_tenant["tenant_id"]
    connector_id = seeded_tenant["connector_id"]
    test_db.add_all(
        [
            Agent(
                tenant_id=tenant_id,
                connector_id=connector_id,
                external_id="agent-1",
                name="Agent 1",
                team_id="team-a",
                team_name="Team Alpha",
                is_active=True,
            ),
            Agent(
                tenant_id=tenant_id,
                connector_id=connector_id,
                external_id="agent-2",
                name="Agent 2",
                team_id="team-b",
                team_name="Team Beta",
                is_active=True,
            ),
        ]
    )
    await test_db.commit()

    token = await _analyst_token(client, seeded_tenant)
    report_id = await _create_report(
        client,
        token,
        "Team Report",
        {
            "metrics": ["total_interactions"],
            "group_by": "team",
            "date_range": {
                "date_from": "2026-03-23T00:00:00+00:00",
                "date_to": "2026-03-24T00:00:00+00:00",
            },
            "display_mode": "table",
        },
    )
    result = await _run_report(client, token, report_id)
    rows = result["data"]
    team_names = {row.get("team_name") for row in rows}
    assert "Team Alpha" in team_names
    assert "Team Beta" in team_names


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
    tenant_id = seeded_tenant["tenant_id"]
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
        "metrics": ["total_interactions", "completed_count"],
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
    assert "completed_count" in row


@pytest.mark.anyio
async def test_report_drilldown_abandoned_metric(client, seeded_tenant):
    token = await _analyst_token(client, seeded_tenant)
    report_id = await _create_report(
        client,
        token,
        "Abandon Drill-down",
        {
            "metrics": ["abandoned_count", "abandon_rate"],
            "group_by": "summary",
            "date_range": {
                "date_from": "2026-03-23T00:00:00+00:00",
                "date_to": "2026-03-24T00:00:00+00:00",
            },
        },
    )
    res = await client.get(
        f"/api/v1/reports/{report_id}/drill-down",
        params={"metric": "abandoned_count", "row": "{}"},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["metric"] == "abandoned_count"
    assert len(body["items"]) == 1
    assert body["items"][0]["abandoned"] is True


@pytest.mark.anyio
async def test_report_drilldown_blocks_service_level(client, seeded_tenant):
    token = await _analyst_token(client, seeded_tenant)
    report_id = await _create_report(
        client,
        token,
        "SL Drill-down",
        {
            "metrics": ["service_level"],
            "group_by": "summary",
            "date_range": {
                "date_from": "2026-03-23T00:00:00+00:00",
                "date_to": "2026-03-24T00:00:00+00:00",
            },
        },
    )
    res = await client.get(
        f"/api/v1/reports/{report_id}/drill-down",
        params={"metric": "service_level", "row": "{}"},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res.status_code == 400
    assert "discrete" in res.json()["detail"].lower()


@pytest.mark.anyio
async def test_report_drilldown_blocks_disposition_group(client, seeded_tenant):
    token = await _analyst_token(client, seeded_tenant)
    report_id = await _create_report(
        client,
        token,
        "Disposition Group",
        {
            "metrics": ["total_interactions"],
            "group_by": "disposition",
            "date_range": {
                "date_from": "2026-03-23T00:00:00+00:00",
                "date_to": "2026-03-24T00:00:00+00:00",
            },
        },
    )
    res = await client.get(
        f"/api/v1/reports/{report_id}/drill-down",
        params={"metric": "total_interactions", "row": "{}"},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res.status_code == 400
    assert "disposition" in res.json()["detail"].lower()


@pytest.mark.anyio
async def test_report_drilldown_agent_row_context(client, seeded_tenant):
    token = await _analyst_token(client, seeded_tenant)
    report_id = await _create_report(
        client,
        token,
        "Agent Completed Drill-down",
        {
            "metrics": ["completed_count"],
            "group_by": "agent",
            "date_range": {
                "date_from": "2026-03-23T00:00:00+00:00",
                "date_to": "2026-03-24T00:00:00+00:00",
            },
        },
    )
    row = {"agent_id": "agent-1", "agent_name": "Agent 1"}
    res = await client.get(
        f"/api/v1/reports/{report_id}/drill-down",
        params={"metric": "completed_count", "row": json.dumps(row)},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res.status_code == 200, res.text
    items = res.json()["items"]
    assert len(items) >= 1
    assert all(item["agent_id"] == "agent-1" for item in items)
    assert all(item["abandoned"] is False for item in items)


@pytest.mark.anyio
async def test_report_drilldown_pagination(client, seeded_tenant, test_db):
    tenant_id = seeded_tenant["tenant_id"]
    connector_id = seeded_tenant["connector_id"]
    queue_id = seeded_tenant["queue_external_id"]
    base = datetime(2026, 3, 23, 4, 0, tzinfo=timezone.utc)

    for index in range(12):
        test_db.add(
            Interaction(
                tenant_id=tenant_id,
                connector_id=connector_id,
                external_id=f"abandon-page-{index}",
                platform="aircall",
                direction="inbound",
                channel="voice",
                agent_id="agent-page",
                agent_name="Page Agent",
                queue_id=queue_id,
                queue_name="Support",
                started_at=base + timedelta(minutes=index),
                answered_at=None,
                ended_at=base + timedelta(minutes=index, seconds=30),
                duration_seconds=30,
                talk_time_seconds=0,
                hold_time_seconds=0,
                queue_time_seconds=15,
                wrap_time_seconds=0,
                ring_time_seconds=0,
                transfer_count=0,
                transferred=False,
                abandoned=True,
                voicemail=False,
                recording_url=None,
                tags=[],
                csat_score=None,
                nps_score=None,
                resolution_status=None,
                fcr=False,
                repeat_contact=False,
                raw_payload={},
            )
        )
    await test_db.commit()

    token = await _analyst_token(client, seeded_tenant)
    report_id = await _create_report(
        client,
        token,
        "Pagination Drill-down",
        {
            "metrics": ["abandoned_count"],
            "group_by": "summary",
            "date_range": {
                "date_from": "2026-03-23T00:00:00+00:00",
                "date_to": "2026-03-24T00:00:00+00:00",
            },
        },
    )

    first = await client.get(
        f"/api/v1/reports/{report_id}/drill-down",
        params={"metric": "abandoned_count", "row": "{}", "limit": 5},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert first.status_code == 200, first.text
    first_body = first.json()
    assert len(first_body["items"]) == 5
    assert first_body["has_more"] is True
    assert first_body["next_cursor"]

    second = await client.get(
        f"/api/v1/reports/{report_id}/drill-down",
        params={
            "metric": "abandoned_count",
            "row": "{}",
            "limit": 5,
            "cursor": first_body["next_cursor"],
        },
        headers={"Authorization": f"Bearer {token}"},
    )
    assert second.status_code == 200, second.text
    second_body = second.json()
    assert len(second_body["items"]) == 5
    first_ids = {item["interaction_id"] for item in first_body["items"]}
    second_ids = {item["interaction_id"] for item in second_body["items"]}
    assert first_ids.isdisjoint(second_ids)


@pytest.mark.anyio
async def test_report_version_history(client, seeded_tenant):
    token = await _analyst_token(client, seeded_tenant)
    report_id = await _create_report(
        client,
        token,
        "Version History",
        {
            "metrics": ["total_interactions"],
            "group_by": "summary",
            "date_range": {
                "date_from": "2026-03-23T00:00:00+00:00",
                "date_to": "2026-03-24T00:00:00+00:00",
            },
        },
    )
    versions = await client.get(
        f"/api/v1/reports/{report_id}/versions",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert versions.status_code == 200, versions.text
    assert len(versions.json()["items"]) == 1

    await client.put(
        f"/api/v1/reports/{report_id}",
        json={
            "name": "Version History Updated",
            "config": {
                "metrics": ["total_interactions", "completed_count"],
                "group_by": "summary",
                "date_range": {
                    "date_from": "2026-03-23T00:00:00+00:00",
                    "date_to": "2026-03-24T00:00:00+00:00",
                },
            },
        },
        headers={"Authorization": f"Bearer {token}"},
    )
    versions_after = await client.get(
        f"/api/v1/reports/{report_id}/versions",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert len(versions_after.json()["items"]) == 2

    restore = await client.post(
        f"/api/v1/reports/{report_id}/versions/1/restore",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert restore.status_code == 200, restore.text

    report = await client.get(
        f"/api/v1/reports/{report_id}",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert report.json()["name"] == "Version History"
    assert report.json()["config"]["metrics"] == ["total_interactions"]


@pytest.mark.anyio
async def test_report_drilldown_viewer_role(client, seeded_tenant):
    analyst_token = await _analyst_token(client, seeded_tenant)
    report_id = await _create_report(
        client,
        analyst_token,
        "Viewer Drill-down",
        {
            "metrics": ["total_interactions"],
            "group_by": "summary",
            "date_range": {
                "date_from": "2026-03-23T00:00:00+00:00",
                "date_to": "2026-03-24T00:00:00+00:00",
            },
        },
    )
    viewer_token = await _viewer_token(client, seeded_tenant)
    res = await client.get(
        f"/api/v1/reports/{report_id}/drill-down",
        params={"metric": "total_interactions", "row": "{}"},
        headers={"Authorization": f"Bearer {viewer_token}"},
    )
    assert res.status_code == 200, res.text
    assert len(res.json()["items"]) >= 1


@pytest.mark.anyio
async def test_report_drilldown_metric_specific_completed(client, seeded_tenant):
    token = await _analyst_token(client, seeded_tenant)
    report_id = await _create_report(
        client,
        token,
        "Completed Drill-down",
        {
            "metrics": ["total_interactions", "completed_count", "abandoned_count"],
            "group_by": "summary",
            "date_range": {
                "date_from": "2026-03-23T00:00:00+00:00",
                "date_to": "2026-03-24T00:00:00+00:00",
            },
        },
    )
    completed = await client.get(
        f"/api/v1/reports/{report_id}/drill-down",
        params={"metric": "completed_count", "row": "{}"},
        headers={"Authorization": f"Bearer {token}"},
    )
    abandoned = await client.get(
        f"/api/v1/reports/{report_id}/drill-down",
        params={"metric": "abandoned_count", "row": "{}"},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert completed.status_code == 200, completed.text
    assert abandoned.status_code == 200, abandoned.text
    completed_ids = {item["interaction_id"] for item in completed.json()["items"]}
    abandoned_ids = {item["interaction_id"] for item in abandoned.json()["items"]}
    assert completed_ids.isdisjoint(abandoned_ids)
    assert all(item["abandoned"] is False for item in completed.json()["items"])
    assert all(item["abandoned"] is True for item in abandoned.json()["items"])


@pytest.mark.anyio
async def test_report_drilldown_bu_access(client, seeded_tenant, test_db):
    tenant_id = seeded_tenant["tenant_id"]
    connector_id = seeded_tenant["connector_id"]
    bu_allowed = uuid.uuid4()
    bu_denied = uuid.uuid4()

    test_db.add(
        BusinessUnit(bu_id=bu_allowed, tenant_id=tenant_id, name="Allowed BU", is_active=True)
    )
    test_db.add(
        BusinessUnit(bu_id=bu_denied, tenant_id=tenant_id, name="Denied BU", is_active=True)
    )
    test_db.add(
        Agent(
            tenant_id=tenant_id,
            connector_id=connector_id,
            external_id="agent-1",
            bu_id=bu_allowed,
            name="Agent 1",
        )
    )
    test_db.add(
        Agent(
            tenant_id=tenant_id,
            connector_id=connector_id,
            external_id="agent-2",
            bu_id=bu_denied,
            name="Agent 2",
        )
    )
    restricted_user = User(
        user_id=uuid.uuid4(),
        tenant_id=tenant_id,
        email="bu-analyst@example.com",
        hashed_password=hash_password("TestPassword123!"),
        full_name="BU Analyst",
        role="analyst",
        is_active=True,
        bu_ids=[str(bu_allowed)],
    )
    test_db.add(restricted_user)
    await test_db.commit()

    login = await client.post(
        "/api/v1/auth/login",
        json={"email": "bu-analyst@example.com", "password": "TestPassword123!"},
    )
    assert login.status_code == 200
    token = login.json()["access_token"]

    report_id = await _create_report(
        client,
        token,
        "BU Drill-down",
        {
            "metrics": ["abandoned_count", "total_interactions"],
            "group_by": "summary",
            "date_range": {
                "date_from": "2026-03-23T00:00:00+00:00",
                "date_to": "2026-03-24T00:00:00+00:00",
            },
        },
    )

    abandoned = await client.get(
        f"/api/v1/reports/{report_id}/drill-down",
        params={"metric": "abandoned_count", "row": "{}"},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert abandoned.status_code == 200, abandoned.text
    assert abandoned.json()["items"] == []

    total = await client.get(
        f"/api/v1/reports/{report_id}/drill-down",
        params={"metric": "total_interactions", "row": "{}"},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert total.status_code == 200, total.text
    assert len(total.json()["items"]) >= 1
    assert all(item["agent_id"] == "agent-1" for item in total.json()["items"])


@pytest.mark.anyio
async def test_report_version_history(client, seeded_tenant):
    token = await _analyst_token(client, seeded_tenant)
    report_id = await _create_report(
        client,
        token,
        "Version History",
        {
            "metrics": ["total_interactions"],
            "group_by": "summary",
            "date_range": {
                "date_from": "2026-03-23T00:00:00+00:00",
                "date_to": "2026-03-24T00:00:00+00:00",
            },
        },
    )
    versions = await client.get(
        f"/api/v1/reports/{report_id}/versions",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert versions.status_code == 200, versions.text
    assert len(versions.json()["items"]) == 1

    await client.put(
        f"/api/v1/reports/{report_id}",
        json={
            "name": "Version History Updated",
            "config": {
                "metrics": ["total_interactions", "completed_count"],
                "group_by": "summary",
                "date_range": {
                    "date_from": "2026-03-23T00:00:00+00:00",
                    "date_to": "2026-03-24T00:00:00+00:00",
                },
            },
        },
        headers={"Authorization": f"Bearer {token}"},
    )
    versions_after = await client.get(
        f"/api/v1/reports/{report_id}/versions",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert len(versions_after.json()["items"]) == 2

    restore = await client.post(
        f"/api/v1/reports/{report_id}/versions/1/restore",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert restore.status_code == 200, restore.text

    report = await client.get(
        f"/api/v1/reports/{report_id}",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert report.json()["name"] == "Version History"
    assert report.json()["config"]["metrics"] == ["total_interactions"]
