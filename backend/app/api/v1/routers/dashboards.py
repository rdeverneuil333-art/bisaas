from __future__ import annotations

import uuid
from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import require_roles
from app.db.models import SavedDashboard, User as UserModel
from app.db.session import get_session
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
    stmt = (
        update(SavedDashboard)
        .where(SavedDashboard.tenant_id == user.tenant_id, SavedDashboard.dashboard_id == did)
        .values(
            name=body.name,
            description=body.description,
            config=body.config,
        )
    )
    result = await session.execute(stmt)
    if result.rowcount == 0:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Dashboard not found")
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
