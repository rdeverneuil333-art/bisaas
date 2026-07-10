from __future__ import annotations

import io
import uuid

import pytest
from httpx import AsyncClient

from app.core.security import hash_password
from app.db.models import Disposition, User


async def _admin_token(client: AsyncClient, test_db, tenant_id: uuid.UUID) -> str:
    admin = User(
        user_id=uuid.uuid4(),
        tenant_id=tenant_id,
        email="admin-import@example.com",
        hashed_password=hash_password("TestPassword123!"),
        full_name="Admin",
        role="admin",
        is_active=True,
    )
    test_db.add(admin)
    await test_db.commit()

    res = await client.post(
        "/api/v1/auth/login",
        json={"email": admin.email, "password": "TestPassword123!"},
    )
    assert res.status_code == 200
    return res.json()["access_token"]


@pytest.mark.anyio
async def test_disposition_import_template(client, seeded_tenant, test_db):
    token = await _admin_token(client, test_db, seeded_tenant["tenant_id"])
    res = await client.get(
        "/api/v1/admin/dispositions/import/template",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res.status_code == 200
    assert "name,external_id,category" in res.text
    assert "Resolved" in res.text


@pytest.mark.anyio
async def test_disposition_import_creates_and_updates(client, seeded_tenant, test_db):
    tenant_id = seeded_tenant["tenant_id"]
    token = await _admin_token(client, test_db, tenant_id)

    csv_create = (
        "name,external_id,category,display_order,is_active\n"
        "Imported Resolved,imp-resolved,service,10,true\n"
        "Imported Sale,imp-sale,conversion,11,true\n"
    )
    res = await client.post(
        "/api/v1/admin/dispositions/import",
        headers={"Authorization": f"Bearer {token}"},
        files={"file": ("dispositions.csv", io.BytesIO(csv_create.encode("utf-8")), "text/csv")},
    )
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["created"] == 2
    assert body["updated"] == 0
    assert body["errors"] == []

    csv_update = (
        "name,external_id,category,display_order,is_active\n"
        "Resolved Updated,imp-resolved,service,20,false\n"
        "Another Code,,callback,3,true\n"
    )
    res2 = await client.post(
        "/api/v1/admin/dispositions/import",
        headers={"Authorization": f"Bearer {token}"},
        files={"file": ("dispositions.csv", io.BytesIO(csv_update.encode("utf-8")), "text/csv")},
    )
    assert res2.status_code == 200, res2.text
    body2 = res2.json()
    assert body2["updated"] == 1
    assert body2["created"] == 1

    from sqlalchemy import select

    result = await test_db.execute(
        select(Disposition).where(Disposition.tenant_id == tenant_id, Disposition.connector_id.is_(None))
    )
    dispositions = result.scalars().all()
    by_external = {d.external_id: d for d in dispositions}

    assert by_external["imp-resolved"].name == "Resolved Updated"
    assert by_external["imp-resolved"].display_order == 20
    assert by_external["imp-resolved"].is_active is False
    assert by_external["csv-another-code"].category == "callback"


@pytest.mark.anyio
async def test_disposition_import_rejects_invalid_csv(client, seeded_tenant, test_db):
    token = await _admin_token(client, test_db, seeded_tenant["tenant_id"])
    res = await client.post(
        "/api/v1/admin/dispositions/import",
        headers={"Authorization": f"Bearer {token}"},
        files={"file": ("bad.csv", io.BytesIO(b"category,display_order\nservice,1\n"), "text/csv")},
    )
    assert res.status_code == 400
    assert "name" in res.json()["detail"].lower()
