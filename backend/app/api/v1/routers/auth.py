from __future__ import annotations

import base64
import secrets
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Optional

import pyotp
from authlib.integrations.starlette_client import OAuth
from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.security import (
    decode_jwt_rs256,
    delete_refresh_token,
    get_current_user,
    hash_password,
    issue_tokens_for_user,
    invalidate_all_user_refresh_tokens,
    verify_password,
)
from app.db.models import Tenant, User as UserModel
from app.db.session import get_redis, get_session
from app.services.crypto.fernet import decrypt_json, encrypt_json
from jose import jwt


router = APIRouter(prefix="/auth", tags=["auth"])


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    user: dict[str, Any]


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class RefreshRequest(BaseModel):
    refresh_token: str


class LogoutRequest(BaseModel):
    refresh_token: str


class ForgotPasswordRequest(BaseModel):
    email: EmailStr


class ResetPasswordRequest(BaseModel):
    email: EmailStr
    otp: str
    new_password: str = Field(min_length=8, max_length=128)


class OAuthState(BaseModel):
    tenant_id: str
    redirect_to: str = "/dashboard"


class MfaVerifyRequest(BaseModel):
    code: str


class MfaDisableRequest(BaseModel):
    password: str
    code: str


class MfaChallengeRequest(BaseModel):
    pre_auth_token: str
    code: str


def _normalize_pem_key(raw: str) -> str:
    return raw.replace("\\n", "\n").strip()


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _encrypt_mfa_secret(secret: str) -> str:
    return encrypt_json({"secret": secret})


def _decrypt_mfa_secret(encrypted: Optional[str]) -> Optional[str]:
    if not encrypted:
        return None
    payload = decrypt_json(encrypted)
    value = payload.get("secret")
    return str(value) if value else None


def _verify_totp(user: UserModel, code: str) -> bool:
    secret = _decrypt_mfa_secret(user.mfa_secret)
    if not secret:
        return False
    return bool(pyotp.TOTP(secret).verify(code, valid_window=1))


def _create_pre_auth_token(user: UserModel) -> str:
    settings = get_settings()
    payload = {
        "sub": str(user.user_id),
        "tenant_id": str(user.tenant_id),
        "type": "pre_auth",
        "exp": int((_utcnow() + timedelta(minutes=5)).timestamp()),
        "jti": str(uuid.uuid4()),
    }
    return jwt.encode(payload, _normalize_pem_key(settings.JWT_PRIVATE_KEY), algorithm="RS256")


def _decode_pre_auth_token(token: str) -> tuple[uuid.UUID, uuid.UUID]:
    settings = get_settings()
    payload = decode_jwt_rs256(token, settings=settings)
    if payload.get("type") != "pre_auth":
        raise ValueError("Invalid pre-auth token")
    user_id = uuid.UUID(str(payload["sub"]))
    tenant_id = uuid.UUID(str(payload["tenant_id"]))
    return user_id, tenant_id


def _otp_key(email: str) -> str:
    return f"otp:{email.lower()}"


def _refresh_key(jti: str) -> str:
    return f"refresh:{jti}"


def _generic_unauthorized() -> HTTPException:
    # Generic message per spec.
    return HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid credentials")


def _encode_state(state: OAuthState) -> str:
    raw = state.model_dump_json().encode("utf-8")
    return base64.urlsafe_b64encode(raw).decode("utf-8")


def _decode_state(state_raw: str) -> OAuthState:
    decoded = base64.urlsafe_b64decode(state_raw.encode("utf-8")).decode("utf-8")
    return OAuthState.model_validate_json(decoded)


def _build_oauth_client() -> OAuth:
    settings = get_settings()
    oauth = OAuth()

    if settings.GOOGLE_CLIENT_ID and settings.GOOGLE_CLIENT_SECRET:
        oauth.register(
            name="google",
            client_id=settings.GOOGLE_CLIENT_ID,
            client_secret=settings.GOOGLE_CLIENT_SECRET,
            authorize_url="https://accounts.google.com/o/oauth2/auth",
            access_token_url="https://oauth2.googleapis.com/token",
            client_kwargs={"scope": "openid email profile"},
        )

    if settings.MICROSOFT_CLIENT_ID and settings.MICROSOFT_CLIENT_SECRET:
        oauth.register(
            name="microsoft",
            client_id=settings.MICROSOFT_CLIENT_ID,
            client_secret=settings.MICROSOFT_CLIENT_SECRET,
            authorize_url="https://login.microsoftonline.com/common/oauth2/v2.0/authorize",
            access_token_url="https://login.microsoftonline.com/common/oauth2/v2.0/token",
            client_kwargs={"scope": "openid email profile"},
        )

    return oauth


@router.post("/login")
async def login(
    body: LoginRequest,
    session: AsyncSession = Depends(get_session),
    redis=Depends(get_redis),
) -> dict:
    stmt = select(UserModel).where(UserModel.email == body.email, UserModel.is_active.is_(True))
    row = await session.execute(stmt)
    user = row.scalar_one_or_none()
    if not user or not verify_password(user.hashed_password, body.password):
        raise _generic_unauthorized()

    if user.mfa_enabled:
        return {
            "mfa_required": True,
            "pre_auth_token": _create_pre_auth_token(user),
        }

    return await issue_tokens_for_user(user, redis)


@router.post("/refresh", response_model=TokenResponse)
async def refresh(
    body: RefreshRequest,
    session: AsyncSession = Depends(get_session),
    redis=Depends(get_redis),
) -> dict:
    settings = get_settings()
    try:
        payload = decode_jwt_rs256(body.refresh_token, settings=settings)
        if payload.get("type") != "refresh":
            raise ValueError("Not a refresh token")
        jti = payload.get("jti")
        user_id_raw = payload.get("sub")
        tenant_id_raw = payload.get("tenant_id")
        if not jti or not user_id_raw or not tenant_id_raw:
            raise ValueError("Missing claims")
        if await redis.get(_refresh_key(str(jti))) is None:
            raise ValueError("Refresh token not in redis")
        user_id = uuid.UUID(str(user_id_raw))
        tenant_id = uuid.UUID(str(tenant_id_raw))
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid refresh token") from e

    user_row = await session.execute(
        select(UserModel).where(
            UserModel.user_id == user_id, UserModel.tenant_id == tenant_id, UserModel.is_active.is_(True)
        )
    )
    user = user_row.scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid refresh token")

    # Rotate refresh token.
    await delete_refresh_token(redis, str(jti), user.user_id)
    return await issue_tokens_for_user(user, redis)


@router.post("/logout")
async def logout(
    body: LogoutRequest,
    user: UserModel = Depends(get_current_user),
    redis=Depends(get_redis),
) -> dict:
    settings = get_settings()
    try:
        payload = decode_jwt_rs256(body.refresh_token, settings=settings)
        jti = payload.get("jti")
        if jti:
            await redis.delete(_refresh_key(str(jti)))
            await redis.srem(f"user_refresh:{user.user_id}", str(jti))
    except Exception:
        # Generic success (avoid leaking whether token existed).
        pass
    return {"status": "ok"}


@router.get("/me")
async def me(
    user: UserModel = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> dict:
    tenant_row = await session.execute(select(Tenant).where(Tenant.tenant_id == user.tenant_id))
    tenant = tenant_row.scalar_one_or_none()
    mfa_setup_required = bool(tenant and tenant.mfa_required and not user.mfa_enabled)
    return {
        "user": {
            "user_id": str(user.user_id),
            "tenant_id": str(user.tenant_id),
            "email": user.email,
            "full_name": user.full_name,
            "role": user.role,
            "is_active": user.is_active,
            "mfa_enabled": user.mfa_enabled,
            "mfa_verified_at": user.mfa_verified_at.isoformat() if user.mfa_verified_at else None,
        },
        "tenant": {
            "name": tenant.name if tenant else None,
            "mfa_required": tenant.mfa_required if tenant else False,
            "timezone": tenant.timezone if tenant else "UTC",
        },
        "mfa_setup_required": mfa_setup_required,
    }


@router.post("/mfa/setup")
async def mfa_setup(
    user: UserModel = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> dict:
    secret = pyotp.random_base32()
    encrypted = _encrypt_mfa_secret(secret)
    await session.execute(
        update(UserModel).where(UserModel.user_id == user.user_id).values(mfa_secret=encrypted)
    )
    await session.commit()
    qr_uri = pyotp.TOTP(secret).provisioning_uri(name=user.email, issuer_name="CCaaS Analytics")
    return {"secret": secret, "qr_uri": qr_uri}


@router.post("/mfa/verify")
async def mfa_verify(
    body: MfaVerifyRequest,
    user: UserModel = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> dict:
    row = await session.execute(select(UserModel).where(UserModel.user_id == user.user_id))
    db_user = row.scalar_one()
    if not _verify_totp(db_user, body.code):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid code. Please try again.")
    now = _utcnow()
    await session.execute(
        update(UserModel)
        .where(UserModel.user_id == user.user_id)
        .values(mfa_enabled=True, mfa_verified_at=now)
    )
    await session.commit()
    return {"verified": True}


@router.post("/mfa/disable")
async def mfa_disable(
    body: MfaDisableRequest,
    user: UserModel = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> dict:
    row = await session.execute(select(UserModel).where(UserModel.user_id == user.user_id))
    db_user = row.scalar_one()
    if not verify_password(db_user.hashed_password, body.password):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid password.")
    if not _verify_totp(db_user, body.code):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid code. Please try again.")
    await session.execute(
        update(UserModel)
        .where(UserModel.user_id == user.user_id)
        .values(mfa_enabled=False, mfa_secret=None, mfa_verified_at=None)
    )
    await session.commit()
    return {"disabled": True}


@router.post("/mfa/challenge", response_model=TokenResponse)
async def mfa_challenge(
    body: MfaChallengeRequest,
    session: AsyncSession = Depends(get_session),
    redis=Depends(get_redis),
) -> dict:
    try:
        user_id, tenant_id = _decode_pre_auth_token(body.pre_auth_token)
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid credentials") from e

    row = await session.execute(
        select(UserModel).where(
            UserModel.user_id == user_id,
            UserModel.tenant_id == tenant_id,
            UserModel.is_active.is_(True),
            UserModel.mfa_enabled.is_(True),
        )
    )
    user = row.scalar_one_or_none()
    if not user or not _verify_totp(user, body.code):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid credentials")

    return await issue_tokens_for_user(user, redis)


@router.post("/forgot-password")
async def forgot_password(
    body: ForgotPasswordRequest,
    redis=Depends(get_redis),
    session: AsyncSession = Depends(get_session),
) -> dict:
    # Generic response to avoid enumeration; still generate OTP.
    otp = f"{secrets.randbelow(1_000_000):06d}"
    await redis.set(_otp_key(body.email), otp, ex=15 * 60)
    row = await session.execute(
        select(UserModel).where(UserModel.email == body.email, UserModel.is_active.is_(True))
    )
    user = row.scalar_one_or_none()
    if user:
        from app.services.email_service import EmailService

        await EmailService().send_password_reset(body.email, otp)
    return {"status": "ok"}


@router.post("/reset-password")
async def reset_password(
    body: ResetPasswordRequest,
    session: AsyncSession = Depends(get_session),
    redis=Depends(get_redis),
) -> dict:
    stmt = select(UserModel).where(UserModel.email == body.email, UserModel.is_active.is_(True))
    row = await session.execute(stmt)
    user = row.scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid OTP or email")

    stored = await redis.get(_otp_key(body.email))
    stored_otp = stored.decode("utf-8") if isinstance(stored, (bytes, bytearray)) else str(stored)
    if not stored_otp or stored_otp != body.otp:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid OTP or email")

    await redis.delete(_otp_key(body.email))

    await session.execute(
        update(UserModel).where(UserModel.user_id == user.user_id).values(hashed_password=hash_password(body.new_password))
    )
    await session.commit()

    await invalidate_all_user_refresh_tokens(redis, user.user_id)
    return {"status": "ok"}


@router.get("/oauth/{provider}")
async def oauth_redirect(
    provider: str,
    request: Request,
    tenant_id: str,
    redirect_to: str = "/dashboard",
) -> Any:
    oauth = _build_oauth_client()
    state = _encode_state(OAuthState(tenant_id=tenant_id, redirect_to=redirect_to))
    redirect_uri = str(request.url_for("oauth_callback", provider=provider))
    return await oauth.registered_client(provider).authorize_redirect(request, redirect_uri, state=state)


@router.get("/oauth/{provider}/callback", name="oauth_callback")
async def oauth_callback(
    provider: str,
    request: Request,
    session: AsyncSession = Depends(get_session),
    redis=Depends(get_redis),
) -> RedirectResponse:
    oauth = _build_oauth_client()
    state_raw = request.query_params.get("state")
    if not state_raw:
        raise HTTPException(status_code=400, detail="Missing oauth state")
    state = _decode_state(state_raw)

    await oauth.registered_client(provider).authorize_access_token(request)
    client = oauth.registered_client(provider)

    if provider == "google":
        resp = await client.get("https://openidconnect.googleapis.com/v1/userinfo")
        userinfo: Dict[str, Any] = resp.json()
        oauth_sub = userinfo.get("sub")
        email = userinfo.get("email")
        full_name = userinfo.get("name")
    elif provider == "microsoft":
        resp = await client.get("https://graph.microsoft.com/v1.0/me")
        userinfo = resp.json()
        oauth_sub = userinfo.get("id") or userinfo.get("sub") or userinfo.get("oid")
        email = userinfo.get("mail") or userinfo.get("userPrincipalName")
        full_name = userinfo.get("displayName")
    else:
        raise HTTPException(status_code=400, detail="Unsupported OAuth provider")

    if not oauth_sub or not email:
        raise HTTPException(status_code=400, detail="OAuth profile missing email/sub")

    row = await session.execute(
        select(UserModel).where(
            UserModel.oauth_sub == str(oauth_sub),
            UserModel.oauth_provider == provider,
            UserModel.is_active.is_(True),
        )
    )
    user = row.scalar_one_or_none()

    if not user:
        row_email = await session.execute(select(UserModel).where(UserModel.email == email, UserModel.is_active.is_(True)))
        user = row_email.scalar_one_or_none()
        if user:
            await session.execute(
                update(UserModel)
                .where(UserModel.user_id == user.user_id)
                .values(oauth_provider=provider, oauth_sub=str(oauth_sub), full_name=full_name or user.full_name)
            )
            await session.commit()
        else:
            tenant_uuid = uuid.UUID(state.tenant_id)
            user = UserModel(
                tenant_id=tenant_uuid,
                email=email,
                hashed_password=hash_password(secrets.token_urlsafe(32)),
                full_name=full_name,
                role="viewer",
                is_active=True,
                oauth_provider=provider,
                oauth_sub=str(oauth_sub),
            )
            session.add(user)
            await session.commit()

    tokens = await issue_tokens_for_user(user, redis)
    return RedirectResponse(
        url=f"{state.redirect_to}?access_token={tokens['access_token']}&refresh_token={tokens['refresh_token']}"
    )

