from __future__ import annotations

import json
import time
import uuid
from datetime import datetime, timezone
from types import SimpleNamespace

from fastapi import APIRouter, Depends, WebSocket, WebSocketDisconnect, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.security import decode_jwt_rs256
from app.db.models import User as UserModel
from app.db.session import create_redis_from_settings, get_session
from app.services.realtime_service import RealtimeService
from app.services.webhook_recompute import agent_in_bus, allowed_live_bu_ids, get_live_snapshot_for_user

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


_EMPTY_SNAPSHOT = {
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


def _envelope(event_type: str, payload: dict) -> dict:
    return {"type": event_type, "payload": payload, "timestamp": datetime.now(timezone.utc).isoformat()}


@ws_router.websocket("/ws/live")
async def live_ws(websocket: WebSocket, session: AsyncSession = Depends(get_session)) -> None:
    await websocket.accept()

    token = websocket.query_params.get("token")
    if not token:
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return

    settings = get_settings()
    allowed_bu_ids = None
    try:
        payload = decode_jwt_rs256(token, settings=settings)
        # Same rules as get_current_user: access tokens only, for an existing active user.
        if payload.get("type") != "access":
            raise ValueError("Not an access token")
        user_id = uuid.UUID(str(payload.get("sub")))
        tenant_id = uuid.UUID(str(payload.get("tenant_id")))
        row = (
            await session.execute(
                select(UserModel.role, UserModel.bu_ids).where(
                    UserModel.user_id == user_id,
                    UserModel.tenant_id == tenant_id,
                    UserModel.is_active.is_(True),
                )
            )
        ).first()
        if row is None:
            raise ValueError("Unknown or inactive user")
        # Plain values, so nothing needs a live ORM instance for the life of the socket.
        viewer = SimpleNamespace(user_id=user_id, tenant_id=tenant_id, role=row.role, bu_ids=list(row.bu_ids or []))
        allowed_bu_ids = await allowed_live_bu_ids(session, viewer)
    except Exception:
        await session.close()
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return

    restricted = allowed_bu_ids is not None
    if restricted:
        # Restricted viewers get BU-scoped snapshots built on demand; end the transaction
        # after each use so the socket does not hold a DB connection.
        await session.rollback()
    else:
        # Release the DB connection; the socket may stay open for hours.
        await session.close()

    redis = await create_redis_from_settings(settings)
    realtime = RealtimeService(redis)
    channel = f"tenant:{tenant_id}:live"

    async def scoped_snapshot() -> dict:
        try:
            return await get_live_snapshot_for_user(session, redis, viewer) or dict(_EMPTY_SNAPSHOT)
        finally:
            await session.rollback()

    try:
        if restricted:
            snapshot_payload = await scoped_snapshot()
        else:
            snapshot_raw = await realtime.get_live_snapshot(tenant_id)
            snapshot_payload = _normalize_snapshot(snapshot_raw) if snapshot_raw else dict(_EMPTY_SNAPSHOT)
        await websocket.send_json(_envelope("snapshot", snapshot_payload))
    except Exception:
        await redis.close()
        await session.close()
        raise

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
                except Exception:
                    parsed = None

                if restricted:
                    # The tenant channel carries tenant-wide figures; never forward them as-is.
                    event_type = parsed.get("type") if isinstance(parsed, dict) else None
                    if event_type == "snapshot":
                        await websocket.send_json(_envelope("snapshot", await scoped_snapshot()))
                    elif event_type == "kpi_update":
                        scoped = await scoped_snapshot()
                        await websocket.send_json(_envelope("kpi_update", {"kpis": scoped.get("kpis", {})}))
                    elif event_type == "new_interaction":
                        event_payload = parsed.get("payload") or {}
                        try:
                            visible = await agent_in_bus(session, tenant_id, event_payload.get("agent_id"), allowed_bu_ids)
                        finally:
                            await session.rollback()
                        if visible:
                            await websocket.send_json(parsed)
                    # Anything else (unknown or non-JSON) is dropped for restricted viewers.
                elif parsed is not None:
                    await websocket.send_json(parsed)
                else:
                    await websocket.send_json(_envelope("kpi_update", {"raw": data}))

            if time.time() - last_ping >= 30:
                await websocket.send_json(_envelope("ping", {}))
                last_ping = time.time()

    except WebSocketDisconnect:
        return
    finally:
        try:
            await pubsub.unsubscribe(channel)
        finally:
            await pubsub.close()
            await redis.close()
            await session.close()
