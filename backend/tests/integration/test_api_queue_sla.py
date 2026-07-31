from __future__ import annotations

import uuid
from unittest.mock import AsyncMock, patch

import pytest
from sqlalchemy import select

from app.core.security import hash_password
from app.db.models import Queue, User as UserModel


async def _login(client, email: str, password: str = "TestPassword123!") -> str:
    res = await client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert res.status_code == 200, res.text
    return res.json()["access_token"]


@pytest.fixture
async def admin_user(test_db, seeded_tenant):
    user = UserModel(
        user_id=uuid.uuid4(),
        tenant_id=seeded_tenant["tenant_id"],
        email="admin@example.com",
        hashed_password=hash_password("TestPassword123!"),
        full_name="Admin",
        role="admin",
        is_active=True,
    )
    test_db.add(user)
    await test_db.commit()
    return user


@pytest.mark.anyio
@patch("app.services.webhook_recompute.recompute_tenant_live", new_callable=AsyncMock)
async def test_admin_can_update_queue_sla_seconds(mock_recompute, client, seeded_tenant, admin_user):
    token = await _login(client, admin_user.email)
    headers = {"Authorization": f"Bearer {token}"}
    queue_id = seeded_tenant["queue_external_id"]

    res = await client.put(
        f"/api/v1/admin/queues/{queue_id}/sla",
        json={
            "sla_target_seconds": 45,
            "sla_target_percent": 92.5,
            "short_abandon_seconds": 8,
        },
        headers=headers,
    )
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["sla_target_seconds"] == 45
    assert body["sla_target_percent"] == 92.5
    assert body["short_abandon_seconds"] == 8

    list_res = await client.get("/api/v1/queues", headers=headers)
    assert list_res.status_code == 200
    item = next(i for i in list_res.json()["items"] if i["queue_id"] == queue_id)
    assert item["sla_target_seconds"] == 45
    assert item["sla_target_percent"] == 92.5
    assert item["short_abandon_seconds"] == 8
    mock_recompute.assert_awaited_once()


@pytest.mark.anyio
async def test_analyst_cannot_update_queue_sla(client, seeded_tenant):
    token = await _login(client, seeded_tenant["analyst_email"])
    headers = {"Authorization": f"Bearer {token}"}

    res = await client.put(
        f"/api/v1/admin/queues/{seeded_tenant['queue_external_id']}/sla",
        json={
            "sla_target_seconds": 45,
            "sla_target_percent": 80.0,
            "short_abandon_seconds": 10,
        },
        headers=headers,
    )
    assert res.status_code == 403


@pytest.mark.anyio
async def test_queue_sla_validation(client, seeded_tenant, admin_user):
    token = await _login(client, admin_user.email)
    headers = {"Authorization": f"Bearer {token}"}

    res = await client.put(
        f"/api/v1/admin/queues/{seeded_tenant['queue_external_id']}/sla",
        json={
            "sla_target_seconds": 0,
            "sla_target_percent": 80.0,
            "short_abandon_seconds": 10,
        },
        headers=headers,
    )
    assert res.status_code == 422
