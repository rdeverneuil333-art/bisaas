from __future__ import annotations

import time
from typing import Any, Dict

from redis.asyncio import Redis
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine


async def check_db(engine: AsyncEngine) -> Dict[str, Any]:
    start = time.perf_counter()
    async with engine.connect() as conn:
        await conn.execute(text("SELECT 1"))
    return {"ok": True, "latency_ms": int((time.perf_counter() - start) * 1000)}


async def check_redis(redis: Redis) -> Dict[str, Any]:
    start = time.perf_counter()
    await redis.ping()
    return {"ok": True, "latency_ms": int((time.perf_counter() - start) * 1000)}

