from __future__ import annotations

import uuid
from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import require_roles
from app.db.models import SavedDashboard, User as UserModel
from app.db.session import get_session
from app.services.config_version_service import (
    get_dashboard_revision,
    list_dashboard_revisions,
    record_dashboard_revision,
)
from app.services.dashboard_service import refresh_dashboard

router = APIRouter(prefix="/dashboards", tags=["dashboards"])


class DashboardCreateRequest(BaseModel):
    name: str
    description: Optional[str] = None
    config: Dict[str, Any]


@router.get("")
async def list_dashboards(
    user: UserModel = Depends(require_roles("admin", "supervisor", "analyst", "viewer")),
    session: AsyncSession = Depends(get_session),
) -> Dict[str, Any]:
    stmt = (
        select(SavedDashboard)
        .where(SavedDashboard.tenant_id == user.tenant_id)
        .order_by(SavedDashboard.created_at.desc())
    )
    rows = (await session.execute(stmt)).scalars().all()
    return {
        "items": [
            {
                "dashboard_id": str(d.dashboard_id),
                "name": d.name,
                "description": d.description,
                "config": d.config,
                "created_at": d.created_at.isoformat() if d.created_at else None,
            }
            for d in rows
        ]
    }


@router.post("")
async def create_dashboard(
    body: DashboardCreateRequest,
    user: UserModel = Depends(require_roles("admin", "supervisor", "analyst")),
    session: AsyncSession = Depends(get_session),
) -> Dict[str, Any]:
    dashboard_id = uuid.uuid4()
    dashboard = SavedDashboard(
        dashboard_id=dashboard_id,
        tenant_id=user.tenant_id,
        owner_id=user.user_id,
        name=body.name,
        description=body.description,
        config=body.config,
    )
    session.add(dashboard)
    await session.flush()
    await record_dashboard_revision(session, dashboard, user, change_note="Initial save")
    await session.commit()
    return {"dashboard_id": str(dashboard_id), "status": "ok"}


@router.get("/{dashboard_id}")
async def get_dashboard(
    dashboard_id: str,
    user: UserModel = Depends(require_roles("admin", "supervisor", "analyst", "viewer")),
    session: AsyncSession = Depends(get_session),
) -> Dict[str, Any]:
    did = uuid.UUID(dashboard_id)
    stmt = select(SavedDashboard).where(
        SavedDashboard.tenant_id == user.tenant_id,
        SavedDashboard.dashboard_id == did,
    )
    row = await session.execute(stmt)
    dashboard = row.scalar_one_or_none()
    if not dashboard:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Dashboard not found")
    return {
        "dashboard_id": str(dashboard.dashboard_id),
        "name": dashboard.name,
        "description": dashboard.description,
        "config": dashboard.config,
        "created_at": dashboard.created_at.isoformat() if dashboard.created_at else None,
    }


@router.put("/{dashboard_id}")
async def update_dashboard(
    dashboard_id: str,
    body: DashboardCreateRequest,
    user: UserModel = Depends(require_roles("admin", "supervisor", "analyst")),
    session: AsyncSession = Depends(get_session),
) -> Dict[str, Any]:
    did = uuid.UUID(dashboard_id)
    stmt = select(SavedDashboard).where(
        SavedDashboard.tenant_id == user.tenant_id,
        SavedDashboard.dashboard_id == did,
    )
    dashboard = (await session.execute(stmt)).scalar_one_or_none()
    if not dashboard:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Dashboard not found")

    dashboard.name = body.name
    dashboard.description = body.description
    dashboard.config = body.config
    await record_dashboard_revision(session, dashboard, user, change_note="Saved changes")
    await session.commit()
    return {"status": "ok"}


@router.delete("/{dashboard_id}")
async def delete_dashboard(
    dashboard_id: str,
    user: UserModel = Depends(require_roles("admin", "supervisor", "analyst")),
    session: AsyncSession = Depends(get_session),
) -> Dict[str, Any]:
    did = uuid.UUID(dashboard_id)
    await session.execute(
        delete(SavedDashboard).where(
            SavedDashboard.tenant_id == user.tenant_id,
            SavedDashboard.dashboard_id == did,
        )
    )
    await session.commit()
    return {"status": "ok"}


@router.get("/{dashboard_id}/versions")
async def list_dashboard_versions(
    dashboard_id: str,
    user: UserModel = Depends(require_roles("admin", "supervisor", "analyst", "viewer")),
    session: AsyncSession = Depends(get_session),
) -> Dict[str, Any]:
    did = uuid.UUID(dashboard_id)
    exists = (
        await session.execute(
            select(SavedDashboard.dashboard_id).where(
                SavedDashboard.tenant_id == user.tenant_id,
                SavedDashboard.dashboard_id == did,
            )
        )
    ).scalar_one_or_none()
    if not exists:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Dashboard not found")
    items = await list_dashboard_revisions(session, user.tenant_id, did)
    return {"items": items}


@router.get("/{dashboard_id}/versions/{version_number}")
async def get_dashboard_version(
    dashboard_id: str,
    version_number: int,
    user: UserModel = Depends(require_roles("admin", "supervisor", "analyst", "viewer")),
    session: AsyncSession = Depends(get_session),
) -> Dict[str, Any]:
    did = uuid.UUID(dashboard_id)
    revision = await get_dashboard_revision(session, user.tenant_id, did, version_number)
    if not revision:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Version not found")
    return {
        "revision_id": str(revision.revision_id),
        "dashboard_id": str(revision.dashboard_id),
        "version_number": revision.version_number,
        "name": revision.name,
        "description": revision.description,
        "config": revision.config,
        "changed_by": str(revision.changed_by),
        "change_note": revision.change_note,
        "created_at": revision.created_at.isoformat() if revision.created_at else None,
    }


@router.post("/{dashboard_id}/versions/{version_number}/restore")
async def restore_dashboard_version(
    dashboard_id: str,
    version_number: int,
    user: UserModel = Depends(require_roles("admin", "supervisor", "analyst")),
    session: AsyncSession = Depends(get_session),
) -> Dict[str, Any]:
    did = uuid.UUID(dashboard_id)
    revision = await get_dashboard_revision(session, user.tenant_id, did, version_number)
    if not revision:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Version not found")

    stmt = select(SavedDashboard).where(
        SavedDashboard.tenant_id == user.tenant_id,
        SavedDashboard.dashboard_id == did,
    )
    dashboard = (await session.execute(stmt)).scalar_one_or_none()
    if not dashboard:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Dashboard not found")

    dashboard.name = revision.name
    dashboard.description = revision.description
    dashboard.config = revision.config or {}
    await record_dashboard_revision(
        session,
        dashboard,
        user,
        change_note=f"Restored version {version_number}",
    )
    await session.commit()
    return {"status": "ok", "version_number": version_number}


@router.post("/{dashboard_id}/refresh")
async def refresh_dashboard_endpoint(
    dashboard_id: str,
    user: UserModel = Depends(require_roles("admin", "supervisor", "analyst", "viewer")),
    session: AsyncSession = Depends(get_session),
) -> Dict[str, Any]:
    did = uuid.UUID(dashboard_id)
    stmt = select(SavedDashboard).where(
        SavedDashboard.tenant_id == user.tenant_id,
        SavedDashboard.dashboard_id == did,
    )
    row = await session.execute(stmt)
    dashboard = row.scalar_one_or_none()
    if not dashboard:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Dashboard not found")
    return await refresh_dashboard(dashboard, user.tenant_id, session, user=user)
