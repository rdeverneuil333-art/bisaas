from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, Optional

from redis.asyncio import Redis


class RealtimeService:
    def __init__(self, redis: Redis) -> None:
        self.redis = redis

    def _channel(self, tenant_id: uuid.UUID) -> str:
        return f"tenant:{tenant_id}:live"

    def _snapshot_key(self, tenant_id: uuid.UUID) -> str:
        return f"tenant:{tenant_id}:live:snapshot"

    async def publish_update(self, tenant_id: uuid.UUID, event_type: str, payload: Dict[str, Any]) -> None:
        message = {
            "type": event_type,
            "payload": payload,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }
        await self.redis.publish(self._channel(tenant_id), json.dumps(message))

    async def set_live_snapshot(self, tenant_id: uuid.UUID, snapshot: Dict[str, Any], ttl_seconds: int = 300) -> None:
        await self.redis.set(self._snapshot_key(tenant_id), json.dumps(snapshot), ex=ttl_seconds)

    async def get_live_snapshot(self, tenant_id: uuid.UUID) -> Dict[str, Any]:
        raw = await self.redis.get(self._snapshot_key(tenant_id))
        if not raw:
            return {}
        if isinstance(raw, bytes):
            raw = raw.decode("utf-8")
        return json.loads(raw)

