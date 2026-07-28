from __future__ import annotations

import uuid
from datetime import datetime, timezone
from unittest.mock import AsyncMock, patch

import pytest
from sqlalchemy import select

from app.db.models import AIQueryLog, Interaction, User


@pytest.mark.asyncio
async def test_ai_query_success(client, seeded_tenant):
    login = await client.post(
        "/api/v1/auth/login",
        json={"email": seeded_tenant["analyst_email"], "password": "TestPassword123!"},
    )
    assert login.status_code == 200
    token = login.json()["access_token"]

    mock_answer = {
        "answer": "Your abandon rate today is 12.5%, up from 8.0% last week.",
        "context_used": ["today_kpis", "last_7_days_trends"],
        "tokens_used": 120,
        "latency_ms": 450,
        "provider": "anthropic",
        "query_id": str(uuid.uuid4()),
    }

    with patch("app.api.v1.routers.ai_query.AiQueryService") as MockService:
        instance = MockService.return_value
        instance.answer = AsyncMock(return_value=mock_answer)
        resp = await client.post(
            "/api/v1/ai/query",
            json={"question": "Why did abandon rate spike?"},
            headers={"Authorization": f"Bearer {token}"},
        )

    assert resp.status_code == 200
    body = resp.json()
    assert "answer" in body
    assert isinstance(body["answer"], str)
    assert body["answer"]


@pytest.mark.anyio
async def test_ai_query_context_includes_queue_performance(seeded_tenant, test_db):
    analyst_rows = await test_db.execute(
        select(User).where(User.email == seeded_tenant["analyst_email"])
    )
    analyst = analyst_rows.scalar_one()

    now = datetime.now(timezone.utc)
    test_db.add(
        Interaction(
            tenant_id=seeded_tenant["tenant_id"],
            connector_id=seeded_tenant["connector_id"],
            external_id="call-today",
            platform="aircall",
            direction="inbound",
            channel="voice",
            agent_id="agent-1",
            agent_name="Agent 1",
            queue_id=seeded_tenant["queue_external_id"],
            queue_name="Support",
            started_at=now,
            answered_at=now,
            ended_at=now,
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
            csat_score=4.5,
            nps_score=8,
            resolution_status=None,
            fcr=True,
            repeat_contact=False,
            raw_payload={},
        )
    )
    await test_db.commit()

    from app.services.ai_query_service import AiQueryService

    service = AiQueryService(test_db)
    snapshot = await service._build_context_snapshot(seeded_tenant["tenant_id"], analyst)

    assert "queue_performance" in snapshot
    assert len(snapshot["queue_performance"]) >= 1
    row = snapshot["queue_performance"][0]
    assert row["queue_name"] == "Support"
    assert row["calls_offered"] >= 1
    assert isinstance(row["service_level"], float)
    assert isinstance(row["abandon_rate"], float)


@pytest.mark.asyncio
async def test_ai_query_logs_to_db(client, seeded_tenant, test_db):
    analyst_rows = await test_db.execute(
        select(User).where(User.email == seeded_tenant["analyst_email"])
    )
    analyst = analyst_rows.scalar_one()

    with patch("app.services.ai_query_service.AiQueryService._call_ai", new_callable=AsyncMock) as mock_ai:
        mock_ai.return_value = ("Answer from AI.", 50, "anthropic")
        from app.services.ai_query_service import AiQueryService

        service = AiQueryService(test_db)
        await service.answer("What is SLA?", seeded_tenant["tenant_id"], analyst.user_id)

    rows = (await test_db.execute(select(AIQueryLog))).scalars().all()
    assert len(rows) >= 1
    assert rows[-1].question == "What is SLA?"
    assert rows[-1].ai_response == "Answer from AI."


@pytest.mark.asyncio
async def test_ai_query_viewer_forbidden(client, seeded_tenant):
    login = await client.post(
        "/api/v1/auth/login",
        json={"email": seeded_tenant["viewer_email"], "password": "TestPassword123!"},
    )
    assert login.status_code == 200
    token = login.json()["access_token"]

    resp = await client.post(
        "/api/v1/ai/query",
        json={"question": "What is abandon rate?"},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 403


@pytest.mark.asyncio
async def test_ai_query_rating_patch(client, seeded_tenant):
    login = await client.post(
        "/api/v1/auth/login",
        json={"email": seeded_tenant["analyst_email"], "password": "TestPassword123!"},
    )
    token = login.json()["access_token"]
    query_id = str(uuid.uuid4())

    with patch("app.api.v1.routers.ai_query.AiQueryService") as MockService:
        instance = MockService.return_value
        instance.answer = AsyncMock(
            return_value={
                "answer": "SLA is 85%.",
                "context_used": ["today_kpis"],
                "tokens_used": 80,
                "latency_ms": 200,
                "provider": "anthropic",
                "query_id": query_id,
            }
        )
        post = await client.post(
            "/api/v1/ai/query",
            json={"question": "What is SLA?"},
            headers={"Authorization": f"Bearer {token}"},
        )
    assert post.status_code == 200

    with patch("app.api.v1.routers.ai_query.AiQueryService") as MockService:
        instance = MockService.return_value
        instance.rate_query = AsyncMock(return_value=None)
        patch_resp = await client.patch(
            f"/api/v1/ai/query/{query_id}/rating",
            json={"rating": 5},
            headers={"Authorization": f"Bearer {token}"},
        )
    assert patch_resp.status_code == 200
    assert patch_resp.json().get("status") == "ok"
