from __future__ import annotations

from typing import Any, Dict, List

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import get_current_user, require_roles
from app.db.models import Queue, User as UserModel
from app.db.session import get_session
from app.services.bu_access_service import BUAccessService


router = APIRouter(prefix="/queues", tags=["queues"])


@router.get("")
async def list_queues(
    user: UserModel = Depends(require_roles("admin", "supervisor", "analyst", "viewer")),
    session: AsyncSession = Depends(get_session),
) -> Dict[str, List[Dict[str, Any]]]:
    stmt = select(Queue).where(Queue.tenant_id == user.tenant_id).order_by(Queue.external_id.asc())
    stmt = await BUAccessService().apply_bu_filter(stmt, user, Queue, session)
    rows = (await session.execute(stmt)).scalars().all()
    return {
        "items": [
            {
                "queue_id": q.external_id,
                "external_id": q.external_id,
                "name": q.name,
                "channel": q.channel,
                "sla_target_seconds": q.sla_target_seconds,
                "sla_target_percent": q.sla_target_percent,
                "short_abandon_seconds": q.short_abandon_seconds,
            }
            for q in rows
        ]
    }

