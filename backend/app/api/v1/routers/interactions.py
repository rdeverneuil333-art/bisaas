from __future__ import annotations

import base64
import json
from datetime import datetime
import uuid
from typing import Any, Dict, List, Optional, Tuple

from uuid import UUID as PyUUID

from fastapi import APIRouter, Depends, Query, HTTPException, status
from sqlalchemy import select, and_, or_
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import require_roles
from app.db.models import Interaction, User as UserModel
from app.db.session import get_session
from app.services.bu_access_service import BUAccessService


router = APIRouter(prefix="/interactions", tags=["interactions"])


def _encode_cursor(started_at: datetime, interaction_id) -> str:
    payload = {
        "started_at": started_at.isoformat(),
        "interaction_id": str(interaction_id),
    }
    raw = json.dumps(payload).encode("utf-8")
    return base64.urlsafe_b64encode(raw).decode("utf-8")


def _decode_cursor(cursor: str) -> Dict[str, Any]:
    raw = base64.urlsafe_b64decode(cursor.encode("utf-8")).decode("utf-8")
    return json.loads(raw)


@router.get("")
async def list_interactions(
    limit: int = Query(default=50, ge=1, le=200),
    cursor: Optional[str] = Query(default=None),
    date_from: Optional[datetime] = Query(default=None),
    date_to: Optional[datetime] = Query(default=None),
    agent_id: Optional[str] = Query(default=None),
    queue_id: Optional[str] = Query(default=None),
    channel: Optional[str] = Query(default=None),
    abandoned: Optional[bool] = Query(default=None),
    transferred: Optional[bool] = Query(default=None),
    fcr: Optional[bool] = Query(default=None),
    repeat_contact: Optional[bool] = Query(default=None),
    user: UserModel = Depends(require_roles("admin", "supervisor", "analyst", "viewer")),
    session: AsyncSession = Depends(get_session),
) -> Dict[str, Any]:
    preds = [Interaction.tenant_id == user.tenant_id]
    if date_from is not None:
        preds.append(Interaction.started_at >= date_from)
    if date_to is not None:
        preds.append(Interaction.started_at < date_to)
    if agent_id is not None:
        preds.append(Interaction.agent_id == agent_id)
    if queue_id is not None:
        preds.append(Interaction.queue_id == queue_id)
    if channel is not None:
        preds.append(Interaction.channel == channel)
    if abandoned is not None:
        preds.append(Interaction.abandoned == abandoned)
    if transferred is not None:
        preds.append(Interaction.transferred == transferred)
    if fcr is not None:
        preds.append(Interaction.fcr == fcr)
    if repeat_contact is not None:
        preds.append(Interaction.repeat_contact == repeat_contact)

    order_started_at_desc = Interaction.started_at.desc()
    # Cursor: we page by (started_at desc, interaction_id desc).
    if cursor:
        decoded = _decode_cursor(cursor)
        started_at_raw = datetime.fromisoformat(decoded["started_at"])
        interaction_id_raw = uuid.UUID(decoded["interaction_id"])
        preds.append(
            or_(
                Interaction.started_at < started_at_raw,
                and_(Interaction.started_at == started_at_raw, Interaction.interaction_id < interaction_id_raw),
            )
        )

    stmt = (
        select(Interaction)
        .where(*preds)
        .order_by(Interaction.started_at.desc(), Interaction.interaction_id.desc())
        .limit(limit + 1)
    )
    stmt = await BUAccessService().apply_bu_filter(stmt, user, Interaction, session)
    rows = (await session.execute(stmt)).scalars().all()

    next_cursor = None
    has_more = len(rows) > limit
    if has_more:
        rows = rows[:limit]
        last = rows[-1]
        next_cursor = _encode_cursor(last.started_at, last.interaction_id)

    items = [
        {
            "interaction_id": str(i.interaction_id),
            "tenant_id": str(i.tenant_id),
            "connector_id": str(i.connector_id),
            "external_id": i.external_id,
            "platform": i.platform,
            "direction": i.direction,
            "channel": i.channel,
            "agent_id": i.agent_id,
            "agent_name": i.agent_name,
            "queue_id": i.queue_id,
            "queue_name": i.queue_name,
            "team_id": i.team_id,
            "team_name": i.team_name,
            "started_at": i.started_at.isoformat() if i.started_at else None,
            "ended_at": i.ended_at.isoformat() if i.ended_at else None,
            "answered_at": i.answered_at.isoformat() if i.answered_at else None,
            "duration_seconds": i.duration_seconds,
            "talk_time_seconds": i.talk_time_seconds,
            "hold_time_seconds": i.hold_time_seconds,
            "queue_time_seconds": i.queue_time_seconds,
            "wrap_time_seconds": i.wrap_time_seconds,
            "ring_time_seconds": i.ring_time_seconds,
            "transfer_count": i.transfer_count,
            "transferred": i.transferred,
            "abandoned": i.abandoned,
            "voicemail": i.voicemail,
            "recording_url": i.recording_url,
            "tags": i.tags,
            "csat_score": i.csat_score,
            "nps_score": i.nps_score,
            "resolution_status": i.resolution_status,
            "fcr": i.fcr,
            "repeat_contact": i.repeat_contact,
            "raw_payload": i.raw_payload,
        }
        for i in rows
    ]

    return {"items": items, "next_cursor": next_cursor, "has_more": has_more}


@router.get("/{interaction_id}")
async def get_interaction(
    interaction_id: str,
    user: UserModel = Depends(require_roles("admin", "supervisor", "analyst", "viewer")),
    session: AsyncSession = Depends(get_session),
) -> Dict[str, Any]:
    try:
        interaction_id_uuid = PyUUID(str(interaction_id))
    except ValueError:
        raise HTTPException(status_code=422, detail="interaction_id must be a valid UUID")

    stmt = select(Interaction).where(
        Interaction.tenant_id == user.tenant_id,
        Interaction.interaction_id == interaction_id_uuid,
    )
    stmt = await BUAccessService().apply_bu_filter(stmt, user, Interaction, session)
    row = await session.execute(stmt)
    interaction = row.scalar_one_or_none()
    if not interaction:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Interaction not found")

    i = interaction
    return {
        "interaction_id": str(i.interaction_id),
        "tenant_id": str(i.tenant_id),
        "connector_id": str(i.connector_id),
        "external_id": i.external_id,
        "platform": i.platform,
        "direction": i.direction,
        "channel": i.channel,
        "agent_id": i.agent_id,
        "agent_name": i.agent_name,
        "queue_id": i.queue_id,
        "queue_name": i.queue_name,
        "team_id": i.team_id,
        "team_name": i.team_name,
        "started_at": i.started_at.isoformat() if i.started_at else None,
        "ended_at": i.ended_at.isoformat() if i.ended_at else None,
        "answered_at": i.answered_at.isoformat() if i.answered_at else None,
        "duration_seconds": i.duration_seconds,
        "talk_time_seconds": i.talk_time_seconds,
        "hold_time_seconds": i.hold_time_seconds,
        "queue_time_seconds": i.queue_time_seconds,
        "wrap_time_seconds": i.wrap_time_seconds,
        "ring_time_seconds": i.ring_time_seconds,
        "transfer_count": i.transfer_count,
        "transferred": i.transferred,
        "abandoned": i.abandoned,
        "voicemail": i.voicemail,
        "recording_url": i.recording_url,
        "tags": i.tags,
        "csat_score": i.csat_score,
        "nps_score": i.nps_score,
        "resolution_status": i.resolution_status,
        "fcr": i.fcr,
        "repeat_contact": i.repeat_contact,
        "raw_payload": i.raw_payload,
    }

