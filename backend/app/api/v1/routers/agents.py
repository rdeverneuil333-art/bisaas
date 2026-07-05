from __future__ import annotations

from typing import Any, Dict, List

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.core.security import require_roles, get_current_user
from app.db.models import Agent, User as UserModel
from app.db.session import get_session
from app.services.bu_access_service import BUAccessService


router = APIRouter(prefix="/agents", tags=["agents"])


@router.get("")
async def list_agents(
    user: UserModel = Depends(require_roles("admin", "supervisor", "analyst", "viewer")),
    session: AsyncSession = Depends(get_session),
) -> Dict[str, List[Dict[str, Any]]]:
    stmt = select(Agent).where(Agent.tenant_id == user.tenant_id).order_by(Agent.external_id.asc())
    stmt = await BUAccessService().apply_bu_filter(stmt, user, Agent, session)
    rows = (await session.execute(stmt)).scalars().all()
    return {
        "items": [
            {
                "agent_id": a.external_id,
                "external_id": a.external_id,
                "name": a.name,
                "email": a.email,
                "team_id": a.team_id,
                "team_name": a.team_name,
                "is_active": a.is_active,
                "skills": a.skills,
            }
            for a in rows
        ]
    }

