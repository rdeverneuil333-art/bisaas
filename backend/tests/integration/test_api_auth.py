from __future__ import annotations

import base64
import json
from typing import Any, Dict
from urllib.parse import urlparse, parse_qs

import pytest


@pytest.mark.anyio
async def test_password_reset_flow(client, seeded_tenant, fake_redis):
    email = seeded_tenant["analyst_email"]
    forgot = await client.post("/api/v1/auth/forgot-password", json={"email": email})
    assert forgot.status_code == 200

    stored = await fake_redis.get(f"otp:{email}")
    assert stored is not None
    otp = stored.decode("utf-8") if isinstance(stored, (bytes, bytearray)) else str(stored)

    reset = await client.post(
        "/api/v1/auth/reset-password",
        json={"email": email, "otp": otp, "new_password": "NewPassword123!"},
    )
    assert reset.status_code == 200

    login = await client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "NewPassword123!"},
    )
    assert login.status_code == 200


@pytest.mark.anyio
async def test_full_flow_login_to_metrics(client, seeded_tenant):
    res = await client.post(
        "/api/v1/auth/login",
        json={"email": seeded_tenant["analyst_email"], "password": "TestPassword123!"},
    )
    assert res.status_code == 200
    body = res.json()
    access_token = body["access_token"]

    # Use a fixed date range from the seeded interactions.
    res2 = await client.get(
        "/api/v1/metrics/summary",
        params={
            "date_from": "2026-03-23T00:00:00+00:00",
            "date_to": "2026-03-24T00:00:00+00:00",
        },
        headers={"Authorization": f"Bearer {access_token}"},
    )
    assert res2.status_code == 200
    assert "kpis" in res2.json()


@pytest.mark.anyio
async def test_role_enforcement_viewer_cannot_create_report(client, seeded_tenant):
    res = await client.post(
        "/api/v1/auth/login",
        json={"email": seeded_tenant["viewer_email"], "password": "TestPassword123!"},
    )
    assert res.status_code == 200
    token = res.json()["access_token"]

    res2 = await client.post(
        "/api/v1/reports",
        json={"name": "My report", "config": {"metrics": ["total_interactions"], "date_range": {"date_from": "2026-03-23T00:00:00+00:00", "date_to": "2026-03-24T00:00:00+00:00"}}},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res2.status_code == 403


@pytest.mark.anyio
async def test_token_refresh_flow(client, seeded_tenant):
    res = await client.post(
        "/api/v1/auth/login",
        json={"email": seeded_tenant["analyst_email"], "password": "TestPassword123!"},
    )
    assert res.status_code == 200
    data = res.json()
    refresh_token_1 = data["refresh_token"]

    res2 = await client.post("/api/v1/auth/refresh", json={"refresh_token": refresh_token_1})
    assert res2.status_code == 200
    data2 = res2.json()
    refresh_token_2 = data2["refresh_token"]
    assert refresh_token_2 != refresh_token_1

    # Old refresh token should be invalid after rotation.
    res3 = await client.post("/api/v1/auth/refresh", json={"refresh_token": refresh_token_1})
    assert res3.status_code == 401


class _FakeResp:
    def __init__(self, payload: Dict[str, Any]) -> None:
        self._payload = payload

    def json(self) -> Dict[str, Any]:
        return self._payload


class _FakeOAuthClient:
    async def authorize_access_token(self, request):
        return {}

    async def get(self, url: str):
        # Only userinfo is requested by our auth router.
        if "openidconnect.googleapis.com" in url:
            return _FakeResp({"sub": "oauth-sub-1", "email": "oauth@example.com", "name": "OAuth User"})
        return _FakeResp({"id": "oauth-sub-1", "mail": "oauth@example.com", "displayName": "OAuth User"})


class _FakeOAuth:
    def __init__(self):
        self._client = _FakeOAuthClient()

    def registered_client(self, provider: str):
        return self._client


@pytest.mark.anyio
async def test_oauth_callback_creates_viewer_user(client, test_db, seeded_tenant, monkeypatch):
    # Patch oauth builder to avoid real provider interaction.
    import app.api.v1.routers.auth as auth_router

    monkeypatch.setattr(auth_router, "_build_oauth_client", lambda: _FakeOAuth())

    state = {"tenant_id": str(seeded_tenant["tenant_id"]), "redirect_to": "/dashboard"}
    state_raw = base64.urlsafe_b64encode(json.dumps(state).encode("utf-8")).decode("utf-8")

    res = await client.get(
        "/api/v1/auth/oauth/google/callback",
        params={"state": state_raw, "code": "dummy"},
    )
    # Redirect with tokens in query string.
    assert res.status_code in (302, 303, 307, 308)
    location = res.headers.get("location") or ""
    assert "/dashboard" in location

    # Ensure the user was created as role=viewer.
    from sqlalchemy import select
    from app.db.models import User as UserModel

    row = await test_db.execute(select(UserModel).where(UserModel.email == "oauth@example.com"))
    user = row.scalar_one_or_none()
    assert user is not None
    assert user.role == "viewer"
    assert user.oauth_provider == "google"


@pytest.mark.anyio
async def test_mfa_setup_verify_and_login(client, seeded_tenant):
    import pyotp

    login = await client.post(
        "/api/v1/auth/login",
        json={"email": seeded_tenant["analyst_email"], "password": "TestPassword123!"},
    )
    assert login.status_code == 200
    assert "access_token" in login.json()
    token = login.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    setup = await client.post("/api/v1/auth/mfa/setup", headers=headers)
    assert setup.status_code == 200
    body = setup.json()
    assert body.get("secret")
    assert body.get("qr_uri")
    secret = body["secret"]

    valid_code = pyotp.TOTP(secret).now()
    verify = await client.post("/api/v1/auth/mfa/verify", json={"code": valid_code}, headers=headers)
    assert verify.status_code == 200
    assert verify.json()["verified"] is True

    invalid = await client.post("/api/v1/auth/mfa/verify", json={"code": "000000"}, headers=headers)
    assert invalid.status_code == 400

    mfa_login = await client.post(
        "/api/v1/auth/login",
        json={"email": seeded_tenant["analyst_email"], "password": "TestPassword123!"},
    )
    assert mfa_login.status_code == 200
    mfa_body = mfa_login.json()
    assert mfa_body.get("mfa_required") is True
    assert mfa_body.get("pre_auth_token")
    assert "access_token" not in mfa_body

