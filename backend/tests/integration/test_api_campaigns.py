from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from app.db.models import Campaign, Interaction


@pytest.mark.anyio
async def test_campaigns_api(client, seeded_tenant, test_db):
    tenant_id = seeded_tenant["tenant_id"]
    connector_id = seeded_tenant["connector_id"]
    queue_id = seeded_tenant["queue_external_id"]
    base = datetime(2026, 5, 1, 9, 0, tzinfo=timezone.utc)

    campaign = Campaign(
        tenant_id=tenant_id,
        connector_id=connector_id,
        external_id="camp-1",
        name="Spring Outreach",
        campaign_type="preview",
        status="active",
        target_list_size=100,
        is_active=True,
        settings={},
    )
    test_db.add(campaign)
    await test_db.flush()

    for i in range(5):
        started = base + timedelta(minutes=i * 10)
        test_db.add(
            Interaction(
                tenant_id=tenant_id,
                connector_id=connector_id,
                external_id=f"out-{i}",
                platform="aircall",
                direction="outbound",
                channel="voice",
                agent_id="agent-out-1",
                agent_name="Outbound Agent",
                queue_id=queue_id,
                queue_name="Outbound",
                started_at=started,
                answered_at=started if i < 3 else None,
                ended_at=started + timedelta(minutes=2),
                duration_seconds=90 + i,
                talk_time_seconds=80,
                hold_time_seconds=0,
                queue_time_seconds=0,
                wrap_time_seconds=0,
                ring_time_seconds=0,
                transfer_count=0,
                transferred=False,
                abandoned=i >= 3,
                voicemail=False,
                recording_url=None,
                tags=[],
                csat_score=None,
                nps_score=None,
                disposition_name="Reached" if i < 3 else None,
                resolution_status=None,
                fcr=None,
                repeat_contact=False,
                campaign_id=campaign.campaign_id,
                is_outbound_campaign=True,
                dial_attempt_number=1,
                right_party_contact=True if i < 2 else False,
                raw_payload={},
            )
        )
    await test_db.commit()

    login = await client.post(
        "/api/v1/auth/login",
        json={"email": seeded_tenant["analyst_email"], "password": "TestPassword123!"},
    )
    assert login.status_code == 200
    token = login.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    campaign_id = str(campaign.campaign_id)

    list_res = await client.get("/api/v1/campaigns", headers=headers)
    assert list_res.status_code == 200, list_res.text
    items = list_res.json()["items"]
    assert any(i["campaign_id"] == campaign_id for i in items)

    perf_res = await client.get(
        f"/api/v1/campaigns/{campaign_id}/performance",
        params={
            "date_from": "2026-05-01T00:00:00+00:00",
            "date_to": "2026-05-02T00:00:00+00:00",
        },
        headers=headers,
    )
    assert perf_res.status_code == 200, perf_res.text
    assert perf_res.json()["metrics"]["total_dials"] == 5.0

    agents_res = await client.get(
        f"/api/v1/campaigns/{campaign_id}/agents",
        params={
            "date_from": "2026-05-01T00:00:00+00:00",
            "date_to": "2026-05-02T00:00:00+00:00",
        },
        headers=headers,
    )
    assert agents_res.status_code == 200, agents_res.text
    assert isinstance(agents_res.json()["items"], list)
