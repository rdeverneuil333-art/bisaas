from __future__ import annotations

from datetime import datetime, timedelta, timezone
import uuid
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel
from sqlalchemy import and_, case, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import require_roles, get_current_user
from app.db.session import get_redis, get_session
from app.services.tenant_time import local_day_bounds, tenant_zone_name
from app.services.metrics_engine import MetricsEngine, MetricFilters, interaction_handle_seconds
from app.services.bu_access_service import BUAccessService

from app.db.models import Interaction, Queue, Tenant, User as UserModel
from app.metrics.definitions import abandon_rate_expr, abandon_sums, elapsed_hours, short_abandon_threshold
from app.metrics.service_level import method_options, resolve_method, sl_all_methods, sl_sums, tenant_default_method
from app.metrics.catalog import get_catalog_payload


router = APIRouter(prefix="/metrics", tags=["metrics"])


class SummaryResponse(BaseModel):
    kpis: Dict[str, Any]


@router.get("/summary", response_model=SummaryResponse)
async def summary(
    date_from: datetime,
    date_to: datetime,
    agent_ids: Optional[List[str]] = Query(default=None),
    queue_ids: Optional[List[str]] = Query(default=None),
    channels: Optional[List[str]] = Query(default=None),
    connector_ids: Optional[List[str]] = Query(default=None),
    service_level_method: Optional[str] = Query(default=None, pattern="^(answered|offered|offered_minus_short)$"),
    user: UserModel = Depends(require_roles("admin", "supervisor", "analyst", "viewer")),
    session: AsyncSession = Depends(get_session),
) -> dict:
    filters = MetricFilters(
        date_from=date_from,
        date_to=date_to,
        agent_ids=agent_ids,
        queue_ids=queue_ids,
        channels=channels,
        connector_ids=connector_ids,
        teams=None,
        group_by=None,
        service_level_method=service_level_method,
    )
    engine = MetricsEngine(session)
    kpis = {
        "total_interactions": await engine.compute("total_interactions", user.tenant_id, filters, user=user),
        "abandon_rate": await engine.compute("abandon_rate", user.tenant_id, filters, user=user),
        "avg_handle_time": await engine.compute("avg_handle_time", user.tenant_id, filters, user=user),
        "service_level": await engine.compute("service_level", user.tenant_id, filters, user=user),
        "csat_avg": await engine.compute("csat_avg", user.tenant_id, filters, user=user),
        "fcr_rate": await engine.compute("fcr_rate", user.tenant_id, filters, user=user),
        "avg_speed_of_answer": await engine.compute("avg_speed_of_answer", user.tenant_id, filters, user=user),
        "completed_count": await engine.compute("completed_count", user.tenant_id, filters, user=user),
        "transfer_rate": await engine.compute("transfer_rate", user.tenant_id, filters, user=user),
        "repeat_contact_rate": await engine.compute("repeat_contact_rate", user.tenant_id, filters, user=user),
    }
    return {"kpis": kpis}


@router.get("/service-level-methods")
async def service_level_methods(
    user: UserModel = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> Dict[str, Any]:
    """The Service Level calculations a view can select, and the tenant default."""
    tenant = await session.get(Tenant, user.tenant_id)
    return {
        "options": method_options(),
        "default": tenant_default_method((tenant.settings or {}) if tenant else {}),
    }


def _default_today_range(tz_name: str = "UTC") -> tuple[datetime, datetime]:
    """The tenant-local calendar day containing now."""
    return local_day_bounds(tz_name)


@router.get("/my-performance")
async def my_performance(
    date_from: Optional[datetime] = Query(default=None),
    date_to: Optional[datetime] = Query(default=None),
    user: UserModel = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> Dict[str, Any]:
    if not user.agent_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No agent profile linked to this user.")

    if date_from is None or date_to is None:
        default_from, default_to = _default_today_range(await tenant_zone_name(session, user.tenant_id))
        date_from = date_from or default_from
        date_to = date_to or default_to

    filters = MetricFilters(
        date_from=date_from,
        date_to=date_to,
        agent_ids=[user.agent_id],
    )
    engine = MetricsEngine(session)
    kpis = {
        "total_interactions": await engine.compute("total_interactions", user.tenant_id, filters, user=user),
        "avg_handle_time": await engine.compute("avg_handle_time", user.tenant_id, filters, user=user),
        "avg_talk_time": await engine.compute("avg_talk_time", user.tenant_id, filters, user=user),
        "avg_wrap_time": await engine.compute("avg_wrap_time", user.tenant_id, filters, user=user),
        "fcr_rate": await engine.compute("fcr_rate", user.tenant_id, filters, user=user),
        "csat_avg": await engine.compute("csat_avg", user.tenant_id, filters, user=user),
        "transfer_rate": await engine.compute("transfer_rate", user.tenant_id, filters, user=user),
        "abandon_rate": await engine.compute("abandon_rate", user.tenant_id, filters, user=user),
    }

    agent_name_row = await session.execute(
        select(func.max(Interaction.agent_name)).where(
            Interaction.tenant_id == user.tenant_id,
            Interaction.agent_id == user.agent_id,
        )
    )
    agent_name = agent_name_row.scalar_one_or_none() or user.full_name or user.agent_id

    recent_stmt = (
        select(
            Interaction.interaction_id,
            Interaction.started_at,
            Interaction.queue_name,
            Interaction.channel,
            Interaction.duration_seconds,
            Interaction.disposition_name,
            Interaction.csat_score,
            Interaction.abandoned,
        )
        .where(
            Interaction.tenant_id == user.tenant_id,
            Interaction.agent_id == user.agent_id,
        )
        .order_by(Interaction.started_at.desc())
        .limit(10)
    )
    recent_rows = (await session.execute(recent_stmt)).all()
    recent_interactions = [
        {
            "interaction_id": str(row.interaction_id),
            "started_at": row.started_at.isoformat() if row.started_at else None,
            "queue_name": row.queue_name,
            "channel": row.channel,
            "duration_seconds": row.duration_seconds,
            "disposition_name": row.disposition_name,
            "csat_score": row.csat_score,
            "abandoned": row.abandoned,
        }
        for row in recent_rows
    ]

    return {
        "agent_id": user.agent_id,
        "agent_name": agent_name,
        "period": {"date_from": date_from.isoformat(), "date_to": date_to.isoformat()},
        "kpis": kpis,
        "recent_interactions": recent_interactions,
    }


@router.get("/trend")
async def trend(
    metric: str,
    interval: str = Query(default="hour", pattern="^(30min|hour|day|week)$"),
    group_by: Optional[str] = Query(default=None, pattern="^(queue|agent|channel|team)?$"),
    date_from: datetime = Query(...),
    date_to: datetime = Query(...),
    agent_ids: Optional[List[str]] = Query(default=None),
    queue_ids: Optional[List[str]] = Query(default=None),
    channels: Optional[List[str]] = Query(default=None),
    connector_ids: Optional[List[str]] = Query(default=None),
    teams: Optional[List[str]] = Query(default=None),
    service_level_method: Optional[str] = Query(default=None, pattern="^(answered|offered|offered_minus_short)$"),
    user: UserModel = Depends(require_roles("admin", "supervisor", "analyst", "viewer")),
    session: AsyncSession = Depends(get_session),
) -> List[Dict[str, Any]]:
    filters = MetricFilters(
        date_from=date_from,
        date_to=date_to,
        agent_ids=agent_ids,
        queue_ids=queue_ids,
        channels=channels,
        connector_ids=connector_ids,
        teams=teams,
        group_by=group_by,
        trend_interval=interval,
        service_level_method=service_level_method,
    )
    engine = MetricsEngine(session)
    result = await engine.compute(
        {
            "volume": "volume_trend",
            "aht": "aht_trend",
            "abandon_rate": "abandon_rate_trend",
            "sla": "sla_trend",
            "csat": "csat_trend",
            "fcr": "fcr_trend",
            "repeat_contact": "repeat_contact_rate_trend",
        }.get(metric, "volume_trend"),
        user.tenant_id,
        filters,
        user=user,
    )
    buckets = result.get("buckets", [])
    if result.get("grouped"):
        return [
            {"timestamp": b["key"], "value": b["value"], "series": b["series"]}
            for b in buckets
        ]
    return [{"timestamp": b["key"], "value": b["value"]} for b in buckets]


@router.get("/cx")
async def customer_experience(
    date_from: datetime = Query(...),
    date_to: datetime = Query(...),
    agent_ids: Optional[List[str]] = Query(default=None),
    queue_ids: Optional[List[str]] = Query(default=None),
    channels: Optional[List[str]] = Query(default=None),
    connector_ids: Optional[List[str]] = Query(default=None),
    user: UserModel = Depends(require_roles("admin", "supervisor", "analyst", "viewer")),
    session: AsyncSession = Depends(get_session),
) -> Dict[str, Any]:
    filters = MetricFilters(
        date_from=date_from,
        date_to=date_to,
        agent_ids=agent_ids,
        queue_ids=queue_ids,
        channels=channels,
        connector_ids=connector_ids,
    )
    engine = MetricsEngine(session)
    dist = await engine.compute("csat_distribution", user.tenant_id, filters, user=user)
    scores = dist.get("scores", [1, 2, 3, 4, 5])
    values = dist.get("values", [0, 0, 0, 0, 0])
    csat_distribution = [{"label": str(s), "value": int(v)} for s, v in zip(scores, values)]

    preds = [
        Interaction.tenant_id == user.tenant_id,
        Interaction.started_at >= date_from,
        Interaction.started_at < date_to,
        Interaction.nps_score.is_not(None),
    ]
    bu = BUAccessService()
    total_stmt = select(func.count()).select_from(Interaction).where(*preds)
    total_stmt = await bu.apply_bu_filter(total_stmt, user, Interaction, session)
    nps_total = int(await session.scalar(total_stmt) or 0)
    promoter_pct = neutral_pct = detractor_pct = 0.0
    if nps_total > 0:
        for label, lo, hi in (("promoter", 9, 10), ("neutral", 7, 8), ("detractor", 0, 6)):
            band_preds = [*preds, Interaction.nps_score >= lo, Interaction.nps_score <= hi]
            band_stmt = select(func.count()).select_from(Interaction).where(*band_preds)
            band_stmt = await bu.apply_bu_filter(band_stmt, user, Interaction, session)
            count = int(await session.scalar(band_stmt) or 0)
            pct = round(count / nps_total * 100.0, 1)
            if label == "promoter":
                promoter_pct = pct
            elif label == "neutral":
                neutral_pct = pct
            else:
                detractor_pct = pct

    return {
        "csat_avg": await engine.compute("csat_avg", user.tenant_id, filters, user=user),
        "nps_score": await engine.compute("nps_score", user.tenant_id, filters, user=user),
        "nps_promoters": int(await engine.compute("nps_promoters", user.tenant_id, filters, user=user)),
        "nps_passives": int(await engine.compute("nps_passives", user.tenant_id, filters, user=user)),
        "nps_detractors": int(await engine.compute("nps_detractors", user.tenant_id, filters, user=user)),
        "fcr_rate": await engine.compute("fcr_rate", user.tenant_id, filters, user=user),
        "survey_response_rate": await engine.compute("survey_response_rate", user.tenant_id, filters, user=user),
        "repeat_contact_count": int(await engine.compute("repeat_contact_count", user.tenant_id, filters, user=user)),
        "repeat_contact_rate": await engine.compute("repeat_contact_rate", user.tenant_id, filters, user=user),
        "repeat_by_queue": await engine.compute("repeat_contact_by_queue", user.tenant_id, filters, user=user),
        "repeat_by_channel": await engine.compute("repeat_contact_by_channel", user.tenant_id, filters, user=user),
        "csat_distribution": csat_distribution,
        "nps_breakdown": {
            "promoter_pct": promoter_pct,
            "neutral_pct": neutral_pct,
            "detractor_pct": detractor_pct,
        },
    }


@router.get("/dispositions")
async def disposition_metrics(
    date_from: datetime = Query(...),
    date_to: datetime = Query(...),
    agent_ids: Optional[List[str]] = Query(default=None),
    queue_ids: Optional[List[str]] = Query(default=None),
    channels: Optional[List[str]] = Query(default=None),
    connector_ids: Optional[List[str]] = Query(default=None),
    user: UserModel = Depends(require_roles("admin", "supervisor", "analyst", "viewer")),
    session: AsyncSession = Depends(get_session),
) -> Dict[str, Any]:
    filters = MetricFilters(
        date_from=date_from,
        date_to=date_to,
        agent_ids=agent_ids,
        queue_ids=queue_ids,
        channels=channels,
        connector_ids=connector_ids,
    )
    engine = MetricsEngine(session)
    items = await engine.compute("disposition_distribution", user.tenant_id, filters, user=user)
    return {"items": items if isinstance(items, list) else []}


@router.get("/handle-time-distribution")
async def handle_time_distribution(
    date_from: datetime = Query(...),
    date_to: datetime = Query(...),
    agent_ids: Optional[List[str]] = Query(default=None),
    queue_ids: Optional[List[str]] = Query(default=None),
    channels: Optional[List[str]] = Query(default=None),
    connector_ids: Optional[List[str]] = Query(default=None),
    user: UserModel = Depends(require_roles("admin", "supervisor", "analyst", "viewer")),
    session: AsyncSession = Depends(get_session),
) -> List[Dict[str, Any]]:
    filters = MetricFilters(
        date_from=date_from,
        date_to=date_to,
        agent_ids=agent_ids,
        queue_ids=queue_ids,
        channels=channels,
        connector_ids=connector_ids,
    )
    engine = MetricsEngine(session)
    result = await engine.compute("handle_time_distribution", user.tenant_id, filters, user=user)
    if isinstance(result, dict) and "buckets" in result and "values" in result:
        return [
            {"label": label, "value": value}
            for label, value in zip(result["buckets"], result["values"])
        ]
    if isinstance(result, dict):
        return [{"label": k, "value": v} for k, v in result.items()]
    return []


@router.get("/heatmap")
async def heatmap(
    metric: str = Query(..., pattern="^(volume|aht|abandon_rate)$"),
    date_from: datetime = Query(...),
    date_to: datetime = Query(...),
    connector_ids: Optional[List[str]] = Query(default=None),
    queue_ids: Optional[List[str]] = Query(default=None),
    channels: Optional[List[str]] = Query(default=None),
    direction: Optional[str] = Query(default=None, pattern="^(inbound|outbound)$"),
    user: UserModel = Depends(require_roles("admin", "supervisor", "analyst", "viewer")),
    session: AsyncSession = Depends(get_session),
) -> List[Dict[str, Any]]:
    filters = MetricFilters(
        date_from=date_from,
        date_to=date_to,
        connector_ids=connector_ids,
        queue_ids=queue_ids,
        channels=channels,
        direction=direction,
    )
    engine = MetricsEngine(session)
    metric_key = {
        "volume": "volume_heatmap",
        "aht": "aht_heatmap",
        "abandon_rate": "abandon_heatmap",
    }[metric]
    result = await engine.compute(metric_key, user.tenant_id, filters, user=user)
    matrix = result["values"]
    day_of_week = result["day_of_week"]
    hour_of_day = result["hour_of_day"]

    rows: List[Dict[str, Any]] = []
    for dow in day_of_week:
        for hour in hour_of_day:
            rows.append({"hour": hour, "day": dow, "value": matrix[dow][hour]})
    return rows


@router.get("/agents")
async def agents_metrics(
    date_from: datetime = Query(...),
    date_to: datetime = Query(...),
    sort_by: str = Query(default="total_interactions"),
    sort_dir: str = Query(default="desc", pattern="^(asc|desc)$"),
    limit: int = Query(default=50, ge=1, le=500),
    connector_ids: Optional[List[str]] = Query(default=None),
    team_names: Optional[List[str]] = Query(default=None),
    user: UserModel = Depends(get_current_user),
    _: UserModel = Depends(require_roles("admin", "supervisor", "analyst", "viewer")),
    session: AsyncSession = Depends(get_session),
) -> List[Dict[str, Any]]:
    hours = max(elapsed_hours(date_from, date_to), 1e-9)
    bu = BUAccessService()
    connector_uuid_filter = [uuid.UUID(c) for c in connector_ids] if connector_ids else None

    handle_seconds = interaction_handle_seconds()
    completed_handle = case(
        (
            and_(
                Interaction.abandoned.is_(False),
                Interaction.ended_at.isnot(None),
                handle_seconds > 0,
            ),
            handle_seconds,
        ),
        else_=None,
    )

    stmt = (
        select(
            Interaction.agent_id.label("agent_id"),
            func.max(Interaction.agent_name).label("agent_name"),
            func.max(Interaction.team_name).label("team_name"),
            func.count().label("total_interactions"),
            func.avg(completed_handle).label("avg_handle_time"),
            func.avg(Interaction.queue_time_seconds).label("avg_queue_time"),
            (
                func.sum(case((Interaction.fcr.is_(True), 1), else_=0)) * 100.0 / func.nullif(func.count(), 0)
            ).label("fcr_rate"),
            func.avg(Interaction.csat_score).label("csat_avg"),
            (
                func.sum(case((Interaction.abandoned.is_(True), 1), else_=0)) * 100.0 / func.nullif(func.count(), 0)
            ).label("abandon_rate"),
            (
                func.sum(case((Interaction.transferred.is_(True), 1), else_=0)) * 100.0 / func.nullif(func.count(), 0)
            ).label("transfer_rate"),
            (func.count() / hours).label("contacts_per_hour"),
        )
        .where(
            Interaction.tenant_id == user.tenant_id,
            Interaction.started_at >= date_from,
            Interaction.started_at < date_to,
            Interaction.agent_id.is_not(None),
        )
        .group_by(Interaction.agent_id)
    )
    if connector_uuid_filter:
        stmt = stmt.where(Interaction.connector_id.in_(connector_uuid_filter))
    if team_names:
        stmt = stmt.where(Interaction.team_name.in_(team_names))
    stmt = await bu.apply_bu_filter(stmt, user, Interaction, session)
    rows = (await session.execute(stmt)).mappings().all()

    out: List[Dict[str, Any]] = []
    for row in rows:
        out.append(
            {
                "agent_id": row["agent_id"],
                "agent_name": row["agent_name"] or row["agent_id"],
                "team_name": row["team_name"],
                "total_interactions": int(row["total_interactions"] or 0),
                "avg_handle_time": float(row["avg_handle_time"] or 0),
                "avg_queue_time": float(row["avg_queue_time"] or 0),
                "fcr_rate": round(float(row["fcr_rate"] or 0), 1),
                "csat_avg": float(row["csat_avg"] or 0),
                "abandon_rate": round(float(row["abandon_rate"] or 0), 1),
                "transfer_rate": round(float(row["transfer_rate"] or 0), 1),
                "contacts_per_hour": round(float(row["contacts_per_hour"] or 0), 2),
            }
        )

    reverse = sort_dir == "desc"
    out.sort(key=lambda x: float(x.get(sort_by) or 0.0), reverse=reverse)
    return out[:limit]


@router.get("/queues")
async def queues_metrics(
    date_from: datetime = Query(...),
    date_to: datetime = Query(...),
    connector_ids: Optional[List[str]] = Query(default=None),
    queue_ids: Optional[List[str]] = Query(default=None),
    channels: Optional[List[str]] = Query(default=None),
    service_level_method: Optional[str] = Query(default=None, pattern="^(answered|offered|offered_minus_short)$"),
    user: UserModel = Depends(get_current_user),
    _: UserModel = Depends(require_roles("admin", "supervisor", "analyst", "viewer")),
    session: AsyncSession = Depends(get_session),
) -> List[Dict[str, Any]]:
    tenant = await session.get(Tenant, user.tenant_id)
    sl_method = resolve_method(service_level_method, (tenant.settings or {}) if tenant else {})
    hours = max(elapsed_hours(date_from, date_to), 1e-9)
    bu = BUAccessService()
    connector_uuid_filter = [uuid.UUID(c) for c in connector_ids] if connector_ids else None
    queue_join = and_(
        Queue.tenant_id == Interaction.tenant_id,
        Queue.connector_id == Interaction.connector_id,
        Queue.external_id == Interaction.queue_id,
    )

    answered_count = func.sum(case((Interaction.answered_at.isnot(None), 1), else_=0))
    inbound_offered = func.sum(case((Interaction.direction == "inbound", 1), else_=0))
    sl = sl_sums(Queue.sla_target_seconds, Queue.short_abandon_seconds)
    tenant_short = int(((tenant.settings or {}) if tenant else {}).get("short_abandon_seconds") or 10)
    ab = abandon_sums(short_abandon_threshold(tenant_short))

    handle_seconds = interaction_handle_seconds()
    completed_handle = case(
        (
            and_(
                Interaction.abandoned.is_(False),
                Interaction.ended_at.isnot(None),
                handle_seconds > 0,
            ),
            handle_seconds,
        ),
        else_=None,
    )

    stmt = (
        select(
            Interaction.queue_id.label("queue_id"),
            func.max(Interaction.queue_name).label("queue_name"),
            func.max(Queue.channel).label("channel"),
            inbound_offered.label("calls_offered"),
            answered_count.label("calls_answered"),
            func.sum(
                case((and_(Interaction.direction == "inbound", Interaction.abandoned.is_(True)), 1), else_=0)
            ).label("calls_abandoned"),
            abandon_rate_expr(ab).label("abandon_rate"),
            func.avg(Interaction.queue_time_seconds).label("avg_speed_of_answer"),
            *[v.label(f"sl_{k}") for k, v in sl.items()],
            func.max(Queue.sla_target_seconds).label("sla_target_seconds"),
            func.avg(completed_handle).label("avg_handle_time"),
            (func.count() / hours).label("throughput_per_hour"),
        )
        .select_from(Interaction)
        .outerjoin(Queue, queue_join)
        .where(
            Interaction.tenant_id == user.tenant_id,
            Interaction.started_at >= date_from,
            Interaction.started_at < date_to,
            Interaction.queue_id.is_not(None),
        )
        .group_by(Interaction.queue_id)
    )
    if connector_uuid_filter:
        stmt = stmt.where(Interaction.connector_id.in_(connector_uuid_filter))
    if queue_ids:
        stmt = stmt.where(Interaction.queue_id.in_(queue_ids))
    if channels:
        stmt = stmt.where(Interaction.channel.in_(channels))
    stmt = await bu.apply_bu_filter(stmt, user, Interaction, session)
    stmt = await bu.apply_bu_filter(stmt, user, Queue, session)
    rows = (await session.execute(stmt)).mappings().all()

    out: List[Dict[str, Any]] = []
    for row in rows:
        if row["queue_id"] is None:
            continue
        q_sl = sl_all_methods(*(float(row[f"sl_{k}"] or 0) for k in ("met", "answered", "offered", "short")))
        out.append(
            {
                "queue_id": row["queue_id"],
                "queue_name": row["queue_name"] or row["queue_id"],
                "channel": row["channel"],
                "calls_offered": int(row["calls_offered"] or 0),
                "calls_answered": int(row["calls_answered"] or 0),
                "calls_abandoned": int(row["calls_abandoned"] or 0),
                "abandon_rate": round(float(row["abandon_rate"] or 0), 1),
                "avg_speed_of_answer": float(row["avg_speed_of_answer"] or 0),
                "service_level": round(q_sl[sl_method] or 0.0, 1),
                "service_level_method": sl_method,
                **{f"service_level__{m}": round(v or 0.0, 1) for m, v in q_sl.items()},
                "sla_target_seconds": int(row["sla_target_seconds"] or 20),
                "avg_handle_time": float(row["avg_handle_time"] or 0),
                "throughput_per_hour": round(float(row["throughput_per_hour"] or 0), 2),
            }
        )
    return out


@router.get("/realtime")
async def realtime(
    rebuild: bool = Query(default=False),
    user: UserModel = Depends(require_roles("admin", "supervisor", "analyst", "viewer")),
    redis=Depends(get_redis),
    session: AsyncSession = Depends(get_session),
) -> dict:
    from app.services.webhook_recompute import get_live_snapshot_for_user, recompute_tenant_live

    if rebuild:
        await recompute_tenant_live(user.tenant_id)
    # BU-restricted users get a snapshot limited to their business units.
    snapshot = await get_live_snapshot_for_user(session, redis, user)
    return snapshot or {"kpis": {}, "queues": [], "feed": []}


@router.get("/catalog")
async def metrics_catalog(
    user: UserModel = Depends(require_roles("admin", "supervisor", "analyst", "viewer")),
) -> Dict[str, Any]:
    return get_catalog_payload()

