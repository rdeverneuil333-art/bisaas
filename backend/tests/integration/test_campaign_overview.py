"""Audit P2-8 and P3 fixes ported from ccpulse-amazon-connect."""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

import pytest

from app.db.models import Campaign, Interaction

DATE_FROM = datetime(2026, 5, 1, tzinfo=timezone.utc)
DATE_TO = datetime(2026, 5, 2, tzinfo=timezone.utc)


async def _login(client, seeded_tenant) -> dict:
    res = await client.post(
        "/api/v1/auth/login",
        json={"email": seeded_tenant["analyst_email"], "password": "TestPassword123!"},
    )
    assert res.status_code == 200, res.text
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


@pytest.mark.anyio
async def test_overview_dials_cover_only_listed_campaigns(client, seeded_tenant, test_db):
    """Overview dials ignored the status filter and included non-campaign calls."""
    tenant_id = seeded_tenant["tenant_id"]
    connector_id = seeded_tenant["connector_id"]
    campaigns = {}
    for name, status in (("Active", "active"), ("Paused", "paused")):
        c = Campaign(
            tenant_id=tenant_id, connector_id=connector_id, name=name, campaign_type="preview",
            status=status, target_list_size=100, is_active=True, settings={},
        )
        test_db.add(c)
        await test_db.flush()
        campaigns[name] = c
    start = DATE_FROM + timedelta(hours=9)
    for campaign_id, n in ((campaigns["Active"].campaign_id, 2), (campaigns["Paused"].campaign_id, 3), (None, 4)):
        for _ in range(n):
            test_db.add(
                Interaction(
                    tenant_id=tenant_id, connector_id=connector_id, external_id=f"o-{uuid.uuid4().hex[:8]}",
                    platform="amazon_connect", direction="outbound", channel="voice", campaign_id=campaign_id,
                    started_at=start, ended_at=start + timedelta(seconds=30),
                )
            )
    await test_db.commit()
    headers = await _login(client, seeded_tenant)
    params = {"date_from": DATE_FROM.isoformat(), "date_to": DATE_TO.isoformat()}

    active_only = (await client.get("/api/v1/campaigns", params={**params, "status": "active"}, headers=headers)).json()
    assert active_only["overview"]["total_dials"] == 2
    everything = (await client.get("/api/v1/campaigns", params=params, headers=headers)).json()
    assert everything["overview"]["total_dials"] == 5  # manual dials (no campaign) excluded
    none_listed = (await client.get("/api/v1/campaigns", params={**params, "status": "draft"}, headers=headers)).json()
    assert none_listed["overview"]["total_dials"] is None


def test_change_from_zero_has_no_percentage():
    """Previous period 0 showed +100%."""
    from app.services.report_service import _append_comparison_columns

    merged = _append_comparison_columns({"total_interactions": 5}, {"total_interactions": 0}, ["total_interactions"])
    assert merged["total_interactions_change_pct"] is None
    merged = _append_comparison_columns({"total_interactions": 6}, {"total_interactions": 4}, ["total_interactions"])
    assert merged["total_interactions_change_pct"] == 50.0
