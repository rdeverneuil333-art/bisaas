from __future__ import annotations

from datetime import datetime, timezone
import csv
import io
import re
import uuid
from typing import Any, Dict, List, Literal, Optional, get_args
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from fastapi.responses import Response
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import select, update, delete, func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import get_current_user, require_roles
from app.db.models import Interaction, Tenant, User as UserModel, BusinessUnit, Agent, Queue, Disposition, Connector
from app.db.session import get_session
from app.metrics.service_level import tenant_default_method
from app.core.security import hash_password
from app.services.bu_access_service import BUAccessService


router = APIRouter(prefix="/admin", tags=["admin"])

# Every role used by require_roles(); anything else would create a user locked out of every route.
Role = Literal["admin", "supervisor", "analyst", "viewer", "agent"]
VALID_ROLES = frozenset(get_args(Role))


async def _ensure_tenant_bus(session: AsyncSession, tenant_id: uuid.UUID, raw_ids: List[str]) -> List[uuid.UUID]:
    """Parse BU ids and reject any that do not belong to the caller's tenant."""
    try:
        ids = [uuid.UUID(str(x)) for x in raw_ids]
    except ValueError:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid business unit id")
    if not ids:
        return []
    found = set(
        (
            await session.execute(
                select(BusinessUnit.bu_id).where(BusinessUnit.tenant_id == tenant_id, BusinessUnit.bu_id.in_(ids))
            )
        ).scalars()
    )
    if found != set(ids):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Unknown business unit id")
    return ids


class InviteUserRequest(BaseModel):
    email: EmailStr
    full_name: Optional[str] = None
    role: Role = "viewer"


class BusinessUnitCreateRequest(BaseModel):
    name: str
    description: Optional[str] = None
    parent_bu_id: Optional[str] = None


class BusinessUnitUpdateRequest(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    parent_bu_id: Optional[str] = None


class AssignUserBUsRequest(BaseModel):
    bu_ids: list[str]


class AssignBURequest(BaseModel):
    bu_id: Optional[str] = None


class QueueSlaUpdateRequest(BaseModel):
    sla_target_seconds: int = Field(ge=1, le=3600)
    sla_target_percent: float = Field(ge=1.0, le=100.0)
    short_abandon_seconds: int = Field(ge=1, le=60)


class TenantMfaRequest(BaseModel):
    mfa_required: bool


class TenantTimezoneRequest(BaseModel):
    timezone: str


class TenantRealtimeSettingsRequest(BaseModel):
    realtime_sla_seconds: int = Field(ge=1, le=600)
    realtime_sla_percent: float = Field(ge=1.0, le=100.0)
    short_abandon_seconds: int = Field(ge=1, le=60)
    # Default Service Level calculation; omitted keeps the current one.
    service_level_method: Optional[str] = Field(default=None, pattern="^(answered|offered|offered_minus_short)$")


def _realtime_settings_from_tenant(tenant: Tenant | None) -> dict[str, int | float | str]:
    raw = (tenant.settings or {}) if tenant else {}
    return {
        "realtime_sla_seconds": int(raw.get("realtime_sla_seconds") or 20),
        "realtime_sla_percent": float(raw.get("realtime_sla_percent") or 80.0),
        "short_abandon_seconds": int(raw.get("short_abandon_seconds") or 10),
        "service_level_method": tenant_default_method(raw),
    }


@router.get("/tenant/realtime-settings")
async def get_tenant_realtime_settings(
    admin: UserModel = Depends(require_roles("admin")),
    session: AsyncSession = Depends(get_session),
) -> dict[str, int | float | str]:
    tenant = await session.get(Tenant, admin.tenant_id)
    return _realtime_settings_from_tenant(tenant)


@router.put("/tenant/realtime-settings")
async def update_tenant_realtime_settings(
    body: TenantRealtimeSettingsRequest,
    admin: UserModel = Depends(require_roles("admin")),
    session: AsyncSession = Depends(get_session),
) -> dict[str, int | float | str]:
    tenant = await session.get(Tenant, admin.tenant_id)
    if tenant is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Tenant not found")

    merged = dict(tenant.settings or {})
    merged["realtime_sla_seconds"] = body.realtime_sla_seconds
    merged["realtime_sla_percent"] = body.realtime_sla_percent
    merged["short_abandon_seconds"] = body.short_abandon_seconds
    if body.service_level_method:
        merged["service_level_method"] = body.service_level_method

    await session.execute(
        update(Tenant).where(Tenant.tenant_id == admin.tenant_id).values(settings=merged)
    )
    await session.commit()

    from app.services.webhook_recompute import recompute_tenant_live

    await recompute_tenant_live(admin.tenant_id)

    return {
        "realtime_sla_seconds": body.realtime_sla_seconds,
        "realtime_sla_percent": body.realtime_sla_percent,
        "short_abandon_seconds": body.short_abandon_seconds,
        "service_level_method": tenant_default_method(merged),
    }


@router.get("/users")
async def list_users(
    admin: UserModel = Depends(require_roles("admin")),
    session: AsyncSession = Depends(get_session),
) -> Dict[str, Any]:
    stmt = select(UserModel).where(UserModel.tenant_id == admin.tenant_id).order_by(UserModel.created_at.desc())
    rows = (await session.execute(stmt)).scalars().all()
    return {
        "items": [
            {
                "user_id": str(u.user_id),
                "email": u.email,
                "full_name": u.full_name,
                "role": u.role,
                "agent_id": u.agent_id,
                "is_active": u.is_active,
                "last_login": u.last_login.isoformat() if u.last_login else None,
                "bu_ids": list(u.bu_ids or []),
            }
            for u in rows
        ]
    }


def _build_bu_tree(items: list[BusinessUnit]) -> list[dict]:
    by_parent: dict[Optional[uuid.UUID], list[BusinessUnit]] = {}
    for bu in items:
        by_parent.setdefault(bu.parent_bu_id, []).append(bu)
    for k in list(by_parent.keys()):
        by_parent[k].sort(key=lambda x: x.name.lower())

    def build(parent: Optional[uuid.UUID]) -> list[dict]:
        out: list[dict] = []
        for bu in by_parent.get(parent, []):
            out.append(
                {
                    "bu_id": str(bu.bu_id),
                    "name": bu.name,
                    "description": bu.description,
                    "parent_bu_id": str(bu.parent_bu_id) if bu.parent_bu_id else None,
                    "is_active": bu.is_active,
                    "children": build(bu.bu_id),
                }
            )
        return out

    return build(None)


@router.get("/business-units")
async def list_business_units(
    admin: UserModel = Depends(require_roles("admin")),
    session: AsyncSession = Depends(get_session),
) -> dict:
    rows = (
        await session.execute(
            select(BusinessUnit).where(BusinessUnit.tenant_id == admin.tenant_id).order_by(BusinessUnit.created_at.asc())
        )
    ).scalars().all()
    return {"items": _build_bu_tree(list(rows))}


@router.post("/business-units")
async def create_business_unit(
    body: BusinessUnitCreateRequest,
    admin: UserModel = Depends(require_roles("admin")),
    session: AsyncSession = Depends(get_session),
) -> dict:
    parent_id = (await _ensure_tenant_bus(session, admin.tenant_id, [body.parent_bu_id]))[0] if body.parent_bu_id else None
    bu = BusinessUnit(
        bu_id=uuid.uuid4(),
        tenant_id=admin.tenant_id,
        name=body.name,
        description=body.description,
        parent_bu_id=parent_id,
        is_active=True,
    )
    session.add(bu)
    await session.commit()
    return {"status": "ok", "bu_id": str(bu.bu_id)}


@router.put("/business-units/{bu_id}")
async def update_business_unit(
    bu_id: str,
    body: BusinessUnitUpdateRequest,
    admin: UserModel = Depends(require_roles("admin")),
    session: AsyncSession = Depends(get_session),
) -> dict:
    bid = uuid.UUID(bu_id)
    parent_id = (await _ensure_tenant_bus(session, admin.tenant_id, [body.parent_bu_id]))[0] if body.parent_bu_id else None
    if parent_id == bid:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="A business unit cannot be its own parent")
    await session.execute(
        update(BusinessUnit)
        .where(BusinessUnit.tenant_id == admin.tenant_id, BusinessUnit.bu_id == bid)
        .values(
            name=body.name if body.name is not None else BusinessUnit.name,
            description=body.description if body.description is not None else BusinessUnit.description,
            parent_bu_id=parent_id if body.parent_bu_id is not None else BusinessUnit.parent_bu_id,
        )
    )
    await session.commit()
    return {"status": "ok"}


@router.delete("/business-units/{bu_id}")
async def deactivate_business_unit(
    bu_id: str,
    admin: UserModel = Depends(require_roles("admin")),
    session: AsyncSession = Depends(get_session),
) -> dict:
    bid = uuid.UUID(bu_id)
    await session.execute(
        update(BusinessUnit)
        .where(BusinessUnit.tenant_id == admin.tenant_id, BusinessUnit.bu_id == bid)
        .values(is_active=False)
    )
    await session.commit()
    return {"status": "ok"}


@router.put("/users/{user_id}/business-units")
async def assign_user_business_units(
    user_id: str,
    body: AssignUserBUsRequest,
    admin: UserModel = Depends(require_roles("admin")),
    session: AsyncSession = Depends(get_session),
) -> dict:
    uid = uuid.UUID(user_id)
    # Empty array means unrestricted.
    bu_ids = [str(x) for x in await _ensure_tenant_bus(session, admin.tenant_id, body.bu_ids or [])]
    await session.execute(
        update(UserModel)
        .where(UserModel.tenant_id == admin.tenant_id, UserModel.user_id == uid)
        .values(bu_ids=bu_ids)
    )
    await session.commit()
    return {"status": "ok"}


@router.put("/agents/{agent_external_id}/business-unit")
async def assign_agent_business_unit(
    agent_external_id: str,
    body: AssignBURequest,
    admin: UserModel = Depends(require_roles("admin")),
    session: AsyncSession = Depends(get_session),
) -> dict:
    bu_id = uuid.UUID(body.bu_id) if body.bu_id else None
    # Apply to all agent rows matching external_id for this tenant (across connectors).
    await session.execute(
        update(Agent)
        .where(Agent.tenant_id == admin.tenant_id, Agent.external_id == agent_external_id)
        .values(bu_id=bu_id)
    )
    await session.commit()
    return {"status": "ok"}


@router.put("/queues/{queue_external_id}/business-unit")
async def assign_queue_business_unit(
    queue_external_id: str,
    body: AssignBURequest,
    admin: UserModel = Depends(require_roles("admin")),
    session: AsyncSession = Depends(get_session),
) -> dict:
    bu_id = uuid.UUID(body.bu_id) if body.bu_id else None
    await session.execute(
        update(Queue)
        .where(Queue.tenant_id == admin.tenant_id, Queue.external_id == queue_external_id)
        .values(bu_id=bu_id)
    )
    await session.commit()
    return {"status": "ok"}


@router.put("/queues/{queue_external_id}/sla")
async def update_queue_sla(
    queue_external_id: str,
    body: QueueSlaUpdateRequest,
    admin: UserModel = Depends(require_roles("admin")),
    session: AsyncSession = Depends(get_session),
) -> dict[str, Any]:
    result = await session.execute(
        select(Queue).where(
            Queue.tenant_id == admin.tenant_id,
            Queue.external_id == queue_external_id,
        )
    )
    rows = list(result.scalars().all())
    if not rows:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Queue not found")

    await session.execute(
        update(Queue)
        .where(Queue.tenant_id == admin.tenant_id, Queue.external_id == queue_external_id)
        .values(
            sla_target_seconds=body.sla_target_seconds,
            sla_target_percent=body.sla_target_percent,
            short_abandon_seconds=body.short_abandon_seconds,
        )
    )
    await session.commit()

    from app.services.webhook_recompute import recompute_tenant_live

    await recompute_tenant_live(admin.tenant_id)

    return {
        "status": "ok",
        "queue_external_id": queue_external_id,
        "sla_target_seconds": body.sla_target_seconds,
        "sla_target_percent": body.sla_target_percent,
        "short_abandon_seconds": body.short_abandon_seconds,
        "updated": len(rows),
    }


@router.post("/users/invite")
async def invite_user(
    body: InviteUserRequest,
    admin: UserModel = Depends(require_roles("admin")),
    session: AsyncSession = Depends(get_session),
) -> Dict[str, Any]:
    import secrets as secrets_mod

    existing = await session.execute(select(UserModel.user_id).where(func.lower(UserModel.email) == body.email.lower()))
    if existing.first() is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="A user with this email already exists")

    temp_password = secrets_mod.token_urlsafe(12)
    new_user = UserModel(
        user_id=uuid.uuid4(),
        tenant_id=admin.tenant_id,
        email=body.email,
        hashed_password=hash_password(temp_password),
        full_name=body.full_name,
        role=body.role,
        is_active=True,
    )
    session.add(new_user)
    tenant_row = await session.execute(select(Tenant).where(Tenant.tenant_id == admin.tenant_id))
    tenant = tenant_row.scalar_one_or_none()
    tenant_name = tenant.name if tenant else "your organisation"
    try:
        await session.commit()
    except IntegrityError:
        # Concurrent invite for the same email (unique constraint).
        await session.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="A user with this email already exists")

    from app.services.email_service import EmailService

    await EmailService().send_invite(body.email, temp_password, tenant_name)
    return {"status": "ok", "user_id": str(new_user.user_id)}


@router.put("/users/{user_id}/role")
async def change_role(
    user_id: str,
    body: dict,
    admin: UserModel = Depends(require_roles("admin")),
    session: AsyncSession = Depends(get_session),
) -> Dict[str, Any]:
    rid = uuid.UUID(user_id)
    new_role = body.get("role")
    if new_role is None:
        raise HTTPException(status_code=400, detail="Missing role")
    if new_role not in VALID_ROLES:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=f"Unknown role: {new_role}")
    values: Dict[str, Any] = {"role": new_role}
    if "agent_id" in body:
        agent_id = body.get("agent_id")
        values["agent_id"] = agent_id if agent_id else None
    await session.execute(
        update(UserModel).where(UserModel.tenant_id == admin.tenant_id, UserModel.user_id == rid).values(**values)
    )
    await session.commit()
    return {"status": "ok"}


@router.delete("/users/{user_id}")
async def deactivate_user(
    user_id: str,
    admin: UserModel = Depends(require_roles("admin")),
    session: AsyncSession = Depends(get_session),
) -> Dict[str, Any]:
    rid = uuid.UUID(user_id)
    await session.execute(
        update(UserModel).where(UserModel.tenant_id == admin.tenant_id, UserModel.user_id == rid).values(is_active=False)
    )
    await session.commit()
    return {"status": "ok"}


@router.get("/usage")
async def usage(
    admin: UserModel = Depends(require_roles("admin")),
    session: AsyncSession = Depends(get_session),
) -> Dict[str, Any]:
    now = datetime.now(timezone.utc)
    month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)

    interaction_count_stmt = select(func.count()).select_from(Interaction).where(
        Interaction.tenant_id == admin.tenant_id, Interaction.started_at >= month_start, Interaction.started_at < now
    )
    active_users_stmt = select(func.count()).select_from(UserModel).where(
        UserModel.tenant_id == admin.tenant_id, UserModel.is_active.is_(True)
    )

    interaction_count = (await session.execute(interaction_count_stmt)).scalar_one()
    active_users = (await session.execute(active_users_stmt)).scalar_one()

    return {
        "month": month_start.strftime("%Y-%m"),
        "interactions_count": int(interaction_count),
        "active_users": int(active_users),
        # API calls and storage are tracked in production; v1 placeholder.
        "api_calls": None,
        "storage_bytes": None,
    }


@router.put("/tenant/mfa")
async def update_tenant_mfa(
    body: TenantMfaRequest,
    admin: UserModel = Depends(require_roles("admin")),
    session: AsyncSession = Depends(get_session),
) -> Dict[str, Any]:
    await session.execute(
        update(Tenant).where(Tenant.tenant_id == admin.tenant_id).values(mfa_required=body.mfa_required)
    )
    await session.commit()
    return {"mfa_required": body.mfa_required}


@router.put("/tenant/timezone")
async def update_tenant_timezone(
    body: TenantTimezoneRequest,
    admin: UserModel = Depends(require_roles("admin")),
    session: AsyncSession = Depends(get_session),
) -> Dict[str, Any]:
    try:
        ZoneInfo(body.timezone)
    except KeyError as e:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Invalid timezone. Use an IANA timezone string e.g. Africa/Johannesburg",
        ) from e
    await session.execute(
        update(Tenant).where(Tenant.tenant_id == admin.tenant_id).values(timezone=body.timezone)
    )
    await session.commit()
    return {"timezone": body.timezone}


class DispositionCreateRequest(BaseModel):
    external_id: str
    name: str
    category: Optional[str] = None
    display_order: int = 0


class DispositionUpdateRequest(BaseModel):
    name: Optional[str] = None
    category: Optional[str] = None
    display_order: Optional[int] = None
    is_active: Optional[bool] = None


DISPOSITION_CSV_TEMPLATE = (
    "name,external_id,category,display_order,is_active\n"
    "Resolved,disp-resolved,service,0,true\n"
    "Callback,disp-callback,callback,1,true\n"
    "Sale,disp-sale,conversion,2,true\n"
)

_DISPOSITION_HEADER_ALIASES = {
    "disposition_name": "name",
    "disposition": "name",
    "code": "external_id",
    "external": "external_id",
    "order": "display_order",
    "active": "is_active",
    "enabled": "is_active",
}


def _normalize_disposition_header(header: str) -> str:
    key = header.strip().lower().replace(" ", "_")
    return _DISPOSITION_HEADER_ALIASES.get(key, key)


def _parse_disposition_bool(value: Optional[str]) -> Optional[bool]:
    if value is None:
        return None
    text = value.strip().lower()
    if not text:
        return None
    if text in {"true", "yes", "1", "y"}:
        return True
    if text in {"false", "no", "0", "n"}:
        return False
    raise ValueError(f"Invalid boolean value: {value}")


def _slugify_disposition_external_id(name: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    return f"csv-{slug or 'disposition'}"


def _parse_disposition_csv(text: str) -> tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    reader = csv.DictReader(io.StringIO(text))
    if not reader.fieldnames:
        raise ValueError("CSV file is empty or missing a header row.")

    normalized_fields = [_normalize_disposition_header(h) for h in reader.fieldnames]
    if "name" not in normalized_fields:
        raise ValueError("CSV must include a 'name' column.")

    rows: List[Dict[str, Any]] = []
    errors: List[Dict[str, Any]] = []

    for line_number, raw_row in enumerate(reader, start=2):
        mapped: Dict[str, str] = {}
        for original_key, value in raw_row.items():
            if original_key is None:
                continue
            mapped[_normalize_disposition_header(original_key)] = (value or "").strip()

        name = mapped.get("name", "")
        if not name:
            errors.append({"row": line_number, "message": "Name is required."})
            continue

        display_order_raw = mapped.get("display_order", "")
        display_order = 0
        if display_order_raw:
            try:
                display_order = int(display_order_raw)
            except ValueError:
                errors.append({"row": line_number, "message": "display_order must be an integer."})
                continue

        try:
            is_active = _parse_disposition_bool(mapped.get("is_active"))
        except ValueError as exc:
            errors.append({"row": line_number, "message": str(exc)})
            continue

        external_id = mapped.get("external_id") or _slugify_disposition_external_id(name)
        rows.append(
            {
                "row": line_number,
                "name": name,
                "external_id": external_id,
                "category": mapped.get("category") or None,
                "display_order": display_order,
                "is_active": True if is_active is None else is_active,
            }
        )

    return rows, errors


async def _import_disposition_rows(
    session: AsyncSession,
    tenant_id: uuid.UUID,
    rows: List[Dict[str, Any]],
) -> Dict[str, Any]:
    created = 0
    updated = 0
    skipped = 0
    errors: List[Dict[str, Any]] = []

    for row in rows:
        external_id = row["external_id"]
        existing = (
            await session.execute(
                select(Disposition).where(
                    Disposition.tenant_id == tenant_id,
                    Disposition.connector_id.is_(None),
                    Disposition.external_id == external_id,
                )
            )
        ).scalar_one_or_none()

        if existing is None:
            existing = (
                await session.execute(
                    select(Disposition).where(
                        Disposition.tenant_id == tenant_id,
                        Disposition.connector_id.is_(None),
                        func.lower(Disposition.name) == row["name"].lower(),
                    )
                )
            ).scalar_one_or_none()

        if existing:
            existing.name = row["name"]
            existing.category = row["category"]
            existing.display_order = row["display_order"]
            existing.is_active = row["is_active"]
            updated += 1
            continue

        session.add(
            Disposition(
                disposition_id=uuid.uuid4(),
                tenant_id=tenant_id,
                connector_id=None,
                external_id=external_id,
                name=row["name"],
                category=row["category"],
                display_order=row["display_order"],
                is_active=row["is_active"],
            )
        )
        created += 1

    return {
        "created": created,
        "updated": updated,
        "skipped": skipped,
        "errors": errors,
        "total_rows": len(rows),
    }


def _decrypt_connector_credentials(credentials: dict) -> dict:
    if credentials.get("encrypted"):
        from app.services.crypto.fernet import decrypt_json

        return decrypt_json(credentials["encrypted"])
    return credentials


def _connector_instance(connector: Connector):
    from app.api.v1.routers.connectors import _get_connector_instance

    creds = _decrypt_connector_credentials(connector.credentials or {})
    return _get_connector_instance(
        connector.platform,
        connector.connector_id,
        connector.tenant_id,
        creds,
        connector.webhook_secret,
        connector.settings or {},
    )


@router.get("/dispositions")
async def list_dispositions(
    admin: UserModel = Depends(require_roles("admin")),
    session: AsyncSession = Depends(get_session),
) -> Dict[str, Any]:
    rows = (
        await session.execute(
            select(Disposition)
            .where(Disposition.tenant_id == admin.tenant_id)
            .order_by(Disposition.category.nulls_last(), Disposition.display_order, Disposition.name)
        )
    ).scalars().all()
    return {
        "items": [
            {
                "disposition_id": str(d.disposition_id),
                "tenant_id": str(d.tenant_id),
                "connector_id": str(d.connector_id) if d.connector_id else None,
                "external_id": d.external_id,
                "name": d.name,
                "category": d.category,
                "is_active": d.is_active,
                "display_order": d.display_order,
                "created_at": d.created_at.isoformat() if d.created_at else None,
            }
            for d in rows
        ]
    }


@router.post("/dispositions")
async def create_disposition(
    body: DispositionCreateRequest,
    admin: UserModel = Depends(require_roles("admin")),
    session: AsyncSession = Depends(get_session),
) -> Dict[str, Any]:
    disposition = Disposition(
        disposition_id=uuid.uuid4(),
        tenant_id=admin.tenant_id,
        connector_id=None,
        external_id=body.external_id,
        name=body.name,
        category=body.category,
        display_order=body.display_order,
        is_active=True,
    )
    session.add(disposition)
    await session.commit()
    await session.refresh(disposition)
    return {
        "disposition_id": str(disposition.disposition_id),
        "tenant_id": str(disposition.tenant_id),
        "connector_id": None,
        "external_id": disposition.external_id,
        "name": disposition.name,
        "category": disposition.category,
        "is_active": disposition.is_active,
        "display_order": disposition.display_order,
        "created_at": disposition.created_at.isoformat() if disposition.created_at else None,
    }


@router.put("/dispositions/{disposition_id}")
async def update_disposition(
    disposition_id: str,
    body: DispositionUpdateRequest,
    admin: UserModel = Depends(require_roles("admin")),
    session: AsyncSession = Depends(get_session),
) -> Dict[str, Any]:
    did = uuid.UUID(disposition_id)
    row = await session.execute(
        select(Disposition).where(Disposition.tenant_id == admin.tenant_id, Disposition.disposition_id == did)
    )
    disposition = row.scalar_one_or_none()
    if not disposition:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Disposition not found")
    if body.name is not None:
        disposition.name = body.name
    if body.category is not None:
        disposition.category = body.category
    if body.display_order is not None:
        disposition.display_order = body.display_order
    if body.is_active is not None:
        disposition.is_active = body.is_active
    await session.commit()
    await session.refresh(disposition)
    return {
        "disposition_id": str(disposition.disposition_id),
        "tenant_id": str(disposition.tenant_id),
        "connector_id": str(disposition.connector_id) if disposition.connector_id else None,
        "external_id": disposition.external_id,
        "name": disposition.name,
        "category": disposition.category,
        "is_active": disposition.is_active,
        "display_order": disposition.display_order,
        "created_at": disposition.created_at.isoformat() if disposition.created_at else None,
    }


@router.delete("/dispositions/{disposition_id}")
async def deactivate_disposition(
    disposition_id: str,
    admin: UserModel = Depends(require_roles("admin")),
    session: AsyncSession = Depends(get_session),
) -> Dict[str, Any]:
    did = uuid.UUID(disposition_id)
    result = await session.execute(
        update(Disposition)
        .where(Disposition.tenant_id == admin.tenant_id, Disposition.disposition_id == did)
        .values(is_active=False)
    )
    if result.rowcount == 0:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Disposition not found")
    await session.commit()
    return {"deleted": True}


@router.get("/dispositions/import/template")
async def disposition_import_template(
    _admin: UserModel = Depends(require_roles("admin")),
) -> Response:
    return Response(
        content=DISPOSITION_CSV_TEMPLATE,
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="disposition_codes_template.csv"'},
    )


@router.post("/dispositions/import")
async def import_dispositions(
    file: UploadFile = File(...),
    admin: UserModel = Depends(require_roles("admin")),
    session: AsyncSession = Depends(get_session),
) -> Dict[str, Any]:
    if not file.filename or not file.filename.lower().endswith(".csv"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Upload a .csv file.",
        )

    raw = await file.read()
    if not raw:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="CSV file is empty.")

    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="CSV must be UTF-8 encoded.",
        ) from exc

    try:
        rows, parse_errors = _parse_disposition_csv(text)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    if not rows and parse_errors:
        return {
            "created": 0,
            "updated": 0,
            "skipped": 0,
            "errors": parse_errors,
            "total_rows": 0,
        }

    result = await _import_disposition_rows(session, admin.tenant_id, rows)
    result["errors"] = parse_errors + result["errors"]
    await session.commit()
    return result


@router.post("/dispositions/sync")
async def sync_dispositions(
    admin: UserModel = Depends(require_roles("admin")),
    session: AsyncSession = Depends(get_session),
) -> Dict[str, Any]:
    connectors = (
        await session.execute(
            select(Connector).where(Connector.tenant_id == admin.tenant_id, Connector.is_active.is_(True))
        )
    ).scalars().all()
    total = 0
    for connector in connectors:
        instance = _connector_instance(connector)
        sync_fn = getattr(instance, "sync_dispositions", None)
        if sync_fn is None:
            continue
        total += int(await sync_fn(session, admin.tenant_id))
    await session.commit()
    return {"synced": total}

