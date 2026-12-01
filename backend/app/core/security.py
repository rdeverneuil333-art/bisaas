from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Optional

import json
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from jose import JWTError, jwt

from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy import select

from app.core.config import Settings, get_settings
from app.db.session import get_redis, get_session
from app.db.models import User as UserModel
from app.tenancy.context import TenantContext


def _normalize_pem_key(raw: str) -> str:
    # Many .env setups store PEM with escaped newlines (e.g. "\\n") to keep it single-line.
    # jose expects actual newlines.
    return raw.replace("\\n", "\n").strip()


def _extract_tenant_id(payload: Dict[str, Any]) -> Optional[uuid.UUID]:
    # Expected claim name: tenant_id
    raw = payload.get("tenant_id") or payload.get("tid") or payload.get("tenant")
    if raw is None:
        return None
    try:
        return uuid.UUID(str(raw))
    except ValueError:
        return None


def decode_jwt_rs256(token: str, settings: Optional[Settings] = None) -> Dict[str, Any]:
    settings = settings or get_settings()
    try:
        payload = jwt.decode(
            token,
            _normalize_pem_key(settings.JWT_PUBLIC_KEY),
            algorithms=["RS256"],
            options={"verify_aud": False},
        )
        return payload
    except JWTError as e:
        raise ValueError("Invalid JWT") from e


oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/login")

ACCESS_TOKEN_TTL_MINUTES = 15
REFRESH_TOKEN_TTL_DAYS = 30

_ph = PasswordHasher()


def hash_password(password: str) -> str:
    return _ph.hash(password)


def verify_password(hashed_password: str, password: str) -> bool:
    try:
        return _ph.verify(hashed_password, password)
    except VerifyMismatchError:
        return False


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _jwt_base_claims(user: UserModel, jti: str) -> Dict[str, Any]:
    return {
        "sub": str(user.user_id),
        "tenant_id": str(user.tenant_id),
        "role": user.role,
        "email": user.email,
        "iat": int(_utcnow().timestamp()),
        "jti": jti,
    }


def create_access_token(user: UserModel) -> tuple[str, str]:
    jti = str(uuid.uuid4())
    payload = {
        **_jwt_base_claims(user, jti),
        "exp": int((_utcnow() + timedelta(minutes=ACCESS_TOKEN_TTL_MINUTES)).timestamp()),
        "type": "access",
    }
    settings = get_settings()
    token = jwt.encode(payload, _normalize_pem_key(settings.JWT_PRIVATE_KEY), algorithm="RS256")
    return token, jti


def create_refresh_token(user: UserModel) -> tuple[str, str]:
    jti = str(uuid.uuid4())
    payload = {
        **_jwt_base_claims(user, jti),
        "exp": int((_utcnow() + timedelta(days=REFRESH_TOKEN_TTL_DAYS)).timestamp()),
        "type": "refresh",
    }
    settings = get_settings()
    token = jwt.encode(payload, _normalize_pem_key(settings.JWT_PRIVATE_KEY), algorithm="RS256")
    return token, jti


def _refresh_key(jti: str) -> str:
    return f"refresh:{jti}"


def _user_refresh_set(user_id: uuid.UUID) -> str:
    return f"user_refresh:{user_id}"


async def store_refresh_token(redis, user: UserModel, jti: str) -> None:
    value = {
        "user_id": str(user.user_id),
        "tenant_id": str(user.tenant_id),
        "role": user.role,
        "email": user.email,
        "jti": jti,
    }
    # Store refresh token existence in Redis with TTL; also keep an index by user for bulk invalidation.
    await redis.set(_refresh_key(jti), json.dumps(value), ex=int(timedelta(days=REFRESH_TOKEN_TTL_DAYS).total_seconds()))
    await redis.sadd(_user_refresh_set(user.user_id), jti)


async def delete_refresh_token(redis, jti: str, user_id: uuid.UUID) -> None:
    await redis.delete(_refresh_key(jti))
    await redis.srem(_user_refresh_set(user_id), jti)


async def invalidate_all_user_refresh_tokens(redis, user_id: uuid.UUID) -> None:
    set_key = _user_refresh_set(user_id)
    jtis = await redis.smembers(set_key)
    if not jtis:
        await redis.delete(set_key)
        return
    for raw in jtis:
        jti = raw.decode("utf-8") if isinstance(raw, bytes) else str(raw)
        await redis.delete(_refresh_key(jti))
    await redis.delete(set_key)


async def issue_tokens_for_user(user: UserModel, redis) -> dict:
    access_token, _ = create_access_token(user)
    refresh_token, refresh_jti = create_refresh_token(user)
    await store_refresh_token(redis, user, refresh_jti)
    return {
        "access_token": access_token,
        "refresh_token": refresh_token,
        "token_type": "bearer",
        "user": {
            "user_id": str(user.user_id),
            "tenant_id": str(user.tenant_id),
            "email": user.email,
            "full_name": user.full_name,
            "role": user.role,
        },
    }


async def get_current_user(token: str = Depends(oauth2_scheme), session=Depends(get_session)) -> UserModel:
    settings = get_settings()
    try:
        payload = decode_jwt_rs256(token, settings=settings)
        # Only access tokens authenticate API calls. Refresh and pre-auth (MFA pending)
        # tokens are signed with the same key and must be rejected here.
        if payload.get("type") != "access":
            raise ValueError("Not an access token")
        user_id_raw = payload.get("sub")
        tenant_id_raw = payload.get("tenant_id")
        if user_id_raw is None or tenant_id_raw is None:
            raise ValueError("Missing JWT claims")
        user_id = uuid.UUID(str(user_id_raw))
        tenant_id = uuid.UUID(str(tenant_id_raw))
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token") from e

    stmt = (
        # Tenant-scoped lookup; prevents any cross-tenant misbinding.
        select(UserModel).where(UserModel.user_id == user_id, UserModel.tenant_id == tenant_id, UserModel.is_active.is_(True))
    )
    row = await session.execute(stmt)
    user = row.scalar_one_or_none()
    if user is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token")
    return user


def require_roles(*roles: str):
    async def _checker(user: UserModel = Depends(get_current_user)) -> UserModel:
        if user.role not in roles:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Forbidden")
        return user

    return _checker


async def tenant_required(user: UserModel = Depends(get_current_user)) -> TenantContext:
    # Tenant context derived from validated JWT+DB lookup.
    return TenantContext(tenant_id=user.tenant_id)

