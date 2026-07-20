from __future__ import annotations

import pytest


async def _analyst_token(client, seeded_tenant) -> str:
    res = await client.post(
        "/api/v1/auth/login",
        json={"email": seeded_tenant["analyst_email"], "password": "TestPassword123!"},
    )
    assert res.status_code == 200
    return res.json()["access_token"]


@pytest.mark.anyio
async def test_dashboard_crud_and_refresh(client, seeded_tenant):
    token = await _analyst_token(client, seeded_tenant)
    headers = {"Authorization": f"Bearer {token}"}

    create_res = await client.post(
        "/api/v1/dashboards",
        json={
            "name": "Ops Wallboard",
            "config": {
                "metrics": ["total_interactions", "service_level", "csat_avg"],
                "refresh_interval_seconds": 30,
            },
        },
        headers=headers,
    )
    assert create_res.status_code == 200, create_res.text
    dashboard_id = create_res.json()["dashboard_id"]

    list_res = await client.get("/api/v1/dashboards", headers=headers)
    assert list_res.status_code == 200
    items = list_res.json()["items"]
    assert any(item["dashboard_id"] == dashboard_id for item in items)

    get_res = await client.get(f"/api/v1/dashboards/{dashboard_id}", headers=headers)
    assert get_res.status_code == 200
    assert get_res.json()["name"] == "Ops Wallboard"

    refresh_res = await client.post(f"/api/v1/dashboards/{dashboard_id}/refresh", headers=headers)
    assert refresh_res.status_code == 200, refresh_res.text
    payload = refresh_res.json()
    assert payload["dashboard_id"] == dashboard_id
    assert len(payload["widgets"]) == 3
    widget_types = {w["widget_type"] for w in payload["widgets"]}
    assert "kpi_count" in widget_types
    assert "ring" in widget_types
    assert "gauge" in widget_types

    update_res = await client.put(
        f"/api/v1/dashboards/{dashboard_id}",
        json={
            "name": "Ops Wallboard Updated",
            "config": {"metrics": ["total_interactions"], "refresh_interval_seconds": 60},
        },
        headers=headers,
    )
    assert update_res.status_code == 200

    delete_res = await client.delete(f"/api/v1/dashboards/{dashboard_id}", headers=headers)
    assert delete_res.status_code == 200
