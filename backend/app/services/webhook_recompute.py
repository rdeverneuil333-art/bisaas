from __future__ import annotations

from datetime import datetime, time, timezone
import uuid
from typing import Any, Dict, List

from sqlalchemy import and_, delete, func, select, case, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.db.session import create_engine_from_settings, create_redis_from_settings
from app.db.session import create_session_factory
from app.db.models import Agent, Interaction, MetricsCache, Queue
from app.services.metrics_engine import MetricFilters, MetricsEngine
from app.services.realtime_service import RealtimeService


def _feed_row_from_interaction(row: Interaction) -> Dict[str, Any]:
    return {
        "interaction_id": str(row.interaction_id),
        "agent_name": row.agent_name or "Unknown",
        "queue_name": row.queue_name or row.queue_id or "—",
        "channel": row.channel,
        "duration_seconds": row.duration_seconds or 0,
        "abandoned": bool(row.abandoned),
        "started_at": row.started_at.isoformat() if row.started_at else None,
    }


def _feed_row_from_payload(payload: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "interaction_id": str(payload.get("interaction_id", "")),
        "agent_name": payload.get("agent_name") or "Unknown",
        "queue_name": payload.get("queue_name") or payload.get("queue") or "—",
        "channel": payload.get("channel") or "voice",
        "duration_seconds": int(payload.get("duration_seconds") or 0),
        "abandoned": bool(payload.get("abandoned")),
        "started_at": payload.get("started_at"),
    }


async def _count_available_agents(db: AsyncSession, tenant_id: uuid.UUID) -> int:
    agents_in_interaction_stmt = (
        select(func.count(func.distinct(Interaction.agent_id)))
        .select_from(Interaction)
        .where(
            Interaction.tenant_id == tenant_id,
            Interaction.started_at >= func.now() - text("interval '2 minutes'"),
            Interaction.ended_at.is_(None),
            Interaction.abandoned.is_(False),
        )
    )
    agents_in_interaction = int((await db.execute(agents_in_interaction_stmt)).scalar_one() or 0)

    total_active_stmt = (
        select(func.count())
        .select_from(Agent)
        .where(Agent.tenant_id == tenant_id, Agent.is_active.is_(True))
    )
    total_active = int((await db.execute(total_active_stmt)).scalar_one() or 0)

    return max(0, total_active - agents_in_interaction)


async def _build_live_snapshot(
    session: AsyncSession,
    tenant_id: uuid.UUID,
    date_from: datetime,
    date_to: datetime,
) -> Dict[str, Any]:
    metrics_engine = MetricsEngine(session)
    filters = MetricFilters(date_from=date_from, date_to=date_to)

    total_today = await metrics_engine.compute("total_interactions", tenant_id, filters)
    abandon_rate_today = await metrics_engine.compute("abandon_rate", tenant_id, filters)
    avg_handle_time_today = await metrics_engine.compute("avg_handle_time", tenant_id, filters)
    sla_today = await metrics_engine.compute("service_level", tenant_id, filters)

    active_stmt = (
        select(func.count())
        .select_from(Interaction)
        .where(
            Interaction.tenant_id == tenant_id,
            Interaction.started_at >= date_from,
            Interaction.started_at < date_to,
            Interaction.ended_at.is_(None),
        )
    )
    active_now = float((await session.execute(active_stmt)).scalar_one() or 0)

    queue_join = and_(
        Queue.tenant_id == Interaction.tenant_id,
        Queue.connector_id == Interaction.connector_id,
        Queue.external_id == Interaction.queue_id,
    )

    dialect = session.bind.dialect.name
    if dialect == "sqlite":
        longest_wait_expr = func.max(
            case(
                (Interaction.ended_at.is_(None), Interaction.queue_time_seconds),
                else_=0,
            )
        ).label("longest_wait")
    else:
        longest_wait_expr = func.max(
            case(
                (
                    Interaction.ended_at.is_(None),
                    func.extract("epoch", func.now() - Interaction.started_at),
                ),
                else_=0,
            )
        ).label("longest_wait")

    queue_stmt = (
        select(
            Interaction.queue_id.label("queue_id"),
            func.max(Interaction.queue_name).label("queue_name"),
            func.sum(
                case(
                    (
                        and_(Interaction.ended_at.is_(None), Interaction.abandoned.is_(False)),
                        1,
                    ),
                    else_=0,
                )
            ).label("waiting"),
            longest_wait_expr,
            (
                func.sum(
                    case(
                        (
                            and_(
                                Interaction.answered_at.isnot(None),
                                Interaction.queue_time_seconds.isnot(None),
                                Interaction.queue_time_seconds <= Queue.sla_target_seconds,
                            ),
                            1,
                        ),
                        else_=0,
                    )
                )
                * 100.0
                / func.nullif(
                    func.sum(case((Interaction.answered_at.isnot(None), 1), else_=0)),
                    0,
                )
            ).label("sla_pct"),
            func.count(func.distinct(Interaction.agent_id)).label("agents_on_call"),
        )
        .select_from(Interaction)
        .outerjoin(Queue, queue_join)
        .where(
            Interaction.tenant_id == tenant_id,
            Interaction.started_at >= date_from,
            Interaction.started_at < date_to,
            Interaction.queue_id.isnot(None),
        )
        .group_by(Interaction.queue_id)
    )
    queue_rows = (await session.execute(queue_stmt)).mappings().all()
    queues: List[Dict[str, Any]] = []
    for q in queue_rows:
        if q["queue_id"] is None:
            continue
        queues.append(
            {
                "queue_id": str(q["queue_id"]),
                "queue_name": q["queue_name"] or str(q["queue_id"]),
                "waiting": int(q["waiting"] or 0),
                "longest_wait": int(q["longest_wait"] or 0),
                "sla_pct": round(float(q["sla_pct"] or 0), 1),
                "agents_on_call": int(q["agents_on_call"] or 0),
            }
        )

    feed_stmt = (
        select(Interaction)
        .where(
            Interaction.tenant_id == tenant_id,
            Interaction.started_at >= date_from,
            Interaction.started_at < date_to,
        )
        .order_by(Interaction.started_at.desc())
        .limit(20)
    )
    feed_rows = (await session.execute(feed_stmt)).scalars().all()
    feed = [_feed_row_from_interaction(r) for r in feed_rows]

    agents_available = await _count_available_agents(session, tenant_id)

    return {
        "kpis": {
            "total_today": float(total_today),
            "active_now": active_now,
            "abandon_rate_today": float(abandon_rate_today),
            "avg_handle_time_today": float(avg_handle_time_today),
            "sla_today": float(sla_today),
            "agents_available": float(agents_available),
        },
        "queues": queues,
        "feed": feed,
    }


async def recompute_tenant_live(tenant_id: uuid.UUID, *, new_interaction: Dict[str, Any] | None = None) -> None:
    settings = get_settings()
    engine = create_engine_from_settings(settings)
    session_factory = create_session_factory(engine)
    redis = await create_redis_from_settings(settings)
    realtime = RealtimeService(redis)

    try:
        now = datetime.now(timezone.utc)
        date_from = datetime.combine(now.date(), time(0, 0, tzinfo=timezone.utc))
        date_to = now

        async with session_factory() as session:
            await session.execute(delete(MetricsCache).where(MetricsCache.tenant_id == tenant_id))
            await session.commit()

            snapshot_payload = await _build_live_snapshot(session, tenant_id, date_from, date_to)

            if new_interaction is not None:
                feed_item = _feed_row_from_payload(new_interaction)
                snapshot_payload["feed"] = [feed_item, *snapshot_payload["feed"]][:20]

            await realtime.set_live_snapshot(tenant_id, snapshot_payload, ttl_seconds=300)
            await realtime.publish_update(tenant_id, event_type="snapshot", payload=snapshot_payload)
            await realtime.publish_update(
                tenant_id, event_type="kpi_update", payload={"kpis": snapshot_payload["kpis"]}
            )

            if new_interaction is not None:
                await realtime.publish_update(
                    tenant_id,
                    event_type="new_interaction",
                    payload=_feed_row_from_payload(new_interaction),
                )
    finally:
        await redis.close()
