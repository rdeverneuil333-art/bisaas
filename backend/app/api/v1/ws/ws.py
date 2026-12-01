from __future__ import annotations

import json
import time
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, WebSocket, WebSocketDisconnect, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.security import decode_jwt_rs256
from app.db.models import User as UserModel
from app.db.session import create_redis_from_settings, get_session
from app.services.realtime_service import RealtimeService

ws_router = APIRouter(tags=["ws"])


def _normalize_snapshot(raw: dict) -> dict:
    """Ensure snapshot payload has kpis, queues, and feed keys."""
    if "kpis" in raw or "queues" in raw or "feed" in raw:
        return raw
    # Legacy flat KPI dict stored in Redis.
    return {
        "kpis": {
            "total_today": float(raw.get("total_interactions", 0)),
            "active_now": 0,
            "abandon_rate_today": float(raw.get("abandon_rate", 0)),
            "avg_handle_time_today": float(raw.get("avg_handle_time", 0)),
            "sla_today": float(raw.get("service_level", 0)),
        },
        "queues": [],
        "feed": [],
    }


@ws_router.websocket("/ws/live")
async def live_ws(websocket: WebSocket, session: AsyncSession = Depends(get_session)) -> None:
    await websocket.accept()

    token = websocket.query_params.get("token")
    if not token:
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return

    settings = get_settings()
    try:
        payload = decode_jwt_rs256(token, settings=settings)
        # Same rules as get_current_user: access tokens only, for an existing active user.
        if payload.get("type") != "access":
            raise ValueError("Not an access token")
        user_id = uuid.UUID(str(payload.get("sub")))
        tenant_id = uuid.UUID(str(payload.get("tenant_id")))
        user = (
            await session.execute(
                select(UserModel.user_id).where(
                    UserModel.user_id == user_id,
                    UserModel.tenant_id == tenant_id,
                    UserModel.is_active.is_(True),
                )
            )
        ).scalar_one_or_none()
        if user is None:
            raise ValueError("Unknown or inactive user")
    except Exception:
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return
    finally:
        # Release the DB connection; the socket may stay open for hours.
        await session.close()

    redis = await create_redis_from_settings(settings)
    realtime = RealtimeService(redis)
    channel = f"tenant:{tenant_id}:live"

    snapshot_raw = await realtime.get_live_snapshot(tenant_id)
    snapshot_payload = _normalize_snapshot(snapshot_raw) if snapshot_raw else {
        "kpis": {
            "total_today": 0,
            "active_now": 0,
            "abandon_rate_today": 0,
            "avg_handle_time_today": 0,
            "sla_today": 0,
        },
        "queues": [],
        "feed": [],
    }
    await websocket.send_json(
        {
            "type": "snapshot",
            "payload": snapshot_payload,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }
    )

    pubsub = redis.pubsub()
    await pubsub.subscribe(channel)

    last_ping = time.time()
    try:
        while True:
            msg = await pubsub.get_message(ignore_subscribe_messages=True, timeout=1.0)
            if msg and msg.get("type") == "message":
                data = msg.get("data")
                if isinstance(data, bytes):
                    data = data.decode("utf-8")
                try:
                    parsed = json.loads(data)
                    if "payload" not in parsed and "data" in parsed:
                        parsed["payload"] = parsed.pop("data")
                    await websocket.send_json(parsed)
                except Exception:
                    await websocket.send_json(
                        {
                            "type": "kpi_update",
                            "payload": {"raw": data},
                            "timestamp": datetime.now(timezone.utc).isoformat(),
                        }
                    )

            if time.time() - last_ping >= 30:
                await websocket.send_json(
                    {
                        "type": "ping",
                        "payload": {},
                        "timestamp": datetime.now(timezone.utc).isoformat(),
                    }
                )
                last_ping = time.time()

    except WebSocketDisconnect:
        return
    finally:
        try:
            await pubsub.unsubscribe(channel)
        finally:
            await pubsub.close()
            await redis.close()
