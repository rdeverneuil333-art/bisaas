from __future__ import annotations

from datetime import datetime, timezone
import uuid
from typing import Any, Dict, Optional
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, EmailStr
from sqlalchemy import select, update, delete, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import get_current_user, require_roles
from app.db.models import Interaction, Tenant, User as UserModel, BusinessUnit, Agent, Queue, Disposition, Connector
from app.db.session import get_session
from app.core.security import hash_password
from app.services.bu_access_service import BUAccessService


router = APIRouter(prefix="/admin", tags=["admin"])


class InviteUserRequest(BaseModel):
    email: EmailStr
    full_name: Optional[str] = None
    role: str = "viewer"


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


class TenantMfaRequest(BaseModel):
    mfa_required: bool


class TenantTimezoneRequest(BaseModel):
    timezone: str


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
    parent_id = uuid.UUID(body.parent_bu_id) if body.parent_bu_id else None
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
    parent_id = uuid.UUID(body.parent_bu_id) if body.parent_bu_id else None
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
    bu_ids = [str(uuid.UUID(x)) for x in body.bu_ids] if body.bu_ids else []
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


@router.post("/users/invite")
async def invite_user(
    body: InviteUserRequest,
    admin: UserModel = Depends(require_roles("admin")),
    session: AsyncSession = Depends(get_session),
) -> Dict[str, Any]:
    import secrets as secrets_mod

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
    await session.commit()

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

