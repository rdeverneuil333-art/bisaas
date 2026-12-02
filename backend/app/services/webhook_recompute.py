from __future__ import annotations

from datetime import datetime, time, timezone
import hashlib
import json
import uuid
from typing import Any, Dict, List, Optional, Set
from zoneinfo import ZoneInfo

from sqlalchemy import Integer, and_, delete, exists, func, select, case, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.db.session import create_engine_from_settings, create_redis_from_settings
from app.db.session import create_session_factory
from app.db.models import Agent, Interaction, MetricsCache, Queue, Tenant
from app.services.bu_access_service import BUAccessService, interaction_bu_condition
from app.metrics.definitions import dialled_condition, live_contact_condition
from app.metrics.service_level import sl_all_methods, sl_sums, tenant_default_method
from app.services.metrics_engine import MetricFilters, MetricsEngine
from app.services.realtime_service import RealtimeService


def _waiting_in_queue_sql() -> Any:
    """Open inbound-style wait: not ended, not abandoned, not yet answered."""
    return and_(
        Interaction.ended_at.is_(None),
        Interaction.abandoned.is_(False),
        Interaction.answered_at.is_(None),
    )


def _on_call_sql() -> Any:
    """Open and connected to an agent (answered but not ended)."""
    return and_(
        Interaction.ended_at.is_(None),
        Interaction.abandoned.is_(False),
        Interaction.answered_at.isnot(None),
    )


def _realtime_service_level_percent(
    sla_calls_answered: int,
    calls_offered: int,
    short_abandoned: int,
) -> float:
    """Inbound SLA % for live tile; capped at 100 even if source rows drift."""
    eligible = max(calls_offered - short_abandoned, 0)
    if eligible <= 0:
        return 0.0
    met = min(sla_calls_answered, eligible)
    return min(round(met / eligible * 100.0, 1), 100.0)


def _effective_sla_seconds(fallback_seconds: int) -> Any:
    """Per-queue SLA seconds with tenant default when queue config is missing."""
    return func.coalesce(Queue.sla_target_seconds, fallback_seconds)


def _effective_short_abandon_seconds(fallback_seconds: int) -> Any:
    """Per-queue short-abandon threshold with tenant default when queue config is missing."""
    return func.coalesce(Queue.short_abandon_seconds, fallback_seconds)


def _queue_join() -> Any:
    return and_(
        Queue.tenant_id == Interaction.tenant_id,
        Queue.connector_id == Interaction.connector_id,
        Queue.external_id == Interaction.queue_id,
    )


def _ix_scope(tenant_id: uuid.UUID, allowed_bu_ids: Optional[Set[uuid.UUID]]) -> tuple:
    """WHERE conditions limiting Interaction rows to the tenant and, for BU-restricted
    viewers, to interactions whose agent or queue is in an allowed BU. Same rule as
    BUAccessService.apply_bu_filter, so live numbers match reports and metrics."""
    conds: tuple = (Interaction.tenant_id == tenant_id,)
    if allowed_bu_ids is None:
        return conds
    return conds + (interaction_bu_condition(allowed_bu_ids),)


def _feed_row_from_interaction(row: Interaction) -> Dict[str, Any]:
    in_progress = row.ended_at is None and not row.abandoned
    duration = row.duration_seconds or 0
    if in_progress and row.started_at is not None:
        duration = max(
            0,
            int((datetime.now(timezone.utc) - row.started_at).total_seconds()),
        )
    return {
        "interaction_id": str(row.interaction_id),
        "agent_name": row.agent_name or "Unknown",
        "queue_name": row.queue_name or row.queue_id or "—",
        "channel": row.channel,
        "duration_seconds": duration,
        "abandoned": bool(row.abandoned),
        "in_progress": in_progress,
        "started_at": row.started_at.isoformat() if row.started_at else None,
    }


def _feed_row_from_payload(payload: Dict[str, Any]) -> Dict[str, Any]:
    abandoned = bool(payload.get("abandoned"))
    in_progress = bool(payload.get("in_progress")) and not abandoned
    return {
        "interaction_id": str(payload.get("interaction_id", "")),
        "agent_name": payload.get("agent_name") or "Unknown",
        "queue_name": payload.get("queue_name") or payload.get("queue") or "—",
        "channel": payload.get("channel") or "voice",
        "duration_seconds": int(payload.get("duration_seconds") or 0),
        "abandoned": abandoned,
        "in_progress": in_progress,
        "started_at": payload.get("started_at"),
    }


def build_new_interaction_event_payload(
    interaction_id: uuid.UUID | str,
    interaction: Any,
) -> Dict[str, Any]:
    """Build WebSocket payload for a newly saved interaction."""
    started_at = getattr(interaction, "started_at", None)
    return {
        "interaction_id": str(interaction_id),
        "agent_id": getattr(interaction, "agent_id", None),
        "agent_name": getattr(interaction, "agent_name", None),
        "queue_id": getattr(interaction, "queue_id", None),
        "queue_name": getattr(interaction, "queue_name", None),
        "channel": getattr(interaction, "channel", None),
        "direction": getattr(interaction, "direction", None),
        "duration_seconds": getattr(interaction, "duration_seconds", None),
        "abandoned": bool(getattr(interaction, "abandoned", False)),
        "started_at": started_at.isoformat() if started_at is not None else None,
    }


async def _tenant_day_bounds(
    session: AsyncSession,
    tenant_id: uuid.UUID,
    now: datetime,
) -> tuple[datetime, datetime]:
    """Return UTC bounds for the current calendar day in the tenant's timezone."""
    tenant = await session.get(Tenant, tenant_id)
    tz_name = tenant.timezone if tenant and tenant.timezone else "UTC"
    try:
        tz = ZoneInfo(tz_name)
    except Exception:
        tz = timezone.utc
    local_now = now.astimezone(tz)
    local_start = datetime.combine(local_now.date(), time.min, tzinfo=tz)
    return local_start.astimezone(timezone.utc), now


async def _load_tenant_realtime_settings(session: AsyncSession, tenant_id: uuid.UUID) -> dict[str, int | float]:
    tenant = await session.get(Tenant, tenant_id)
    raw = (tenant.settings or {}) if tenant else {}
    return {
        "short_abandon_threshold": int(raw.get("short_abandon_seconds") or 10),
        "realtime_sla_seconds": int(raw.get("realtime_sla_seconds") or 20),
        "realtime_sla_percent": float(raw.get("realtime_sla_percent") or 80.0),
    }


async def _build_agents_presence(
    session: AsyncSession,
    tenant_id: uuid.UUID,
    *,
    agent_cap: int | None,
    allowed_bu_ids: Optional[Set[uuid.UUID]] = None,
    since: Optional[datetime] = None,
) -> List[Dict[str, Any]]:
    """Agent status from contact records. "On call" = an open, agent-connected contact
    that started since ``since`` (tenant midnight), however long it has run.

    ACW is approximate: Amazon Connect only reports AfterContactWorkDuration in the
    final contact record, after ACW has ended. Exact live states need the agent
    event stream, which is not ingested."""
    agents_stmt = (
        select(Agent.external_id, Agent.name, Agent.team_name)
        .where(Agent.tenant_id == tenant_id, Agent.is_active.is_(True))
        .order_by(Agent.name.asc())
    )
    if allowed_bu_ids is not None:
        agents_stmt = agents_stmt.where(Agent.bu_id.in_(list(allowed_bu_ids)))
    agents = (await session.execute(agents_stmt)).all()
    if agent_cap is not None:
        agents = agents[: max(1, agent_cap)]

    on_call_stmt = (
        select(Interaction.agent_id)
        .where(
            *_ix_scope(tenant_id, allowed_bu_ids),
            *((Interaction.started_at >= since,) if since is not None else ()),
            _on_call_sql(),
            Interaction.agent_id.isnot(None),
        )
        .distinct()
    )
    on_call_ids = {row[0] for row in (await session.execute(on_call_stmt)).all() if row[0]}

    dialect = session.bind.dialect.name
    if dialect == "postgresql":
        acw_end = Interaction.started_at + func.make_interval(
            0,
            0,
            0,
            0,
            0,
            0,
            func.coalesce(Interaction.duration_seconds, 0) + func.coalesce(Interaction.wrap_time_seconds, 0),
        )
    else:
        acw_end = Interaction.ended_at

    acw_stmt = (
        select(Interaction.agent_id)
        .where(
            *_ix_scope(tenant_id, allowed_bu_ids),
            Interaction.ended_at.isnot(None),
            Interaction.ended_at >= func.now() - text("interval '3 minutes'"),
            Interaction.wrap_time_seconds > 0,
            acw_end >= func.now() - text("interval '1 minute'"),
            Interaction.agent_id.isnot(None),
        )
        .distinct()
    )
    acw_ids = {row[0] for row in (await session.execute(acw_stmt)).all() if row[0]}

    presence: List[Dict[str, Any]] = []
    for external_id, name, team_name in agents:
        if external_id in on_call_ids:
            status = "on_call"
        elif external_id in acw_ids:
            status = "acw"
        else:
            status = "available"
        presence.append(
            {
                "agent_id": external_id,
                "name": name or external_id,
                "team_name": team_name or "—",
                "status": status,
            }
        )
    return presence


def _agent_status_counts(presence: List[Dict[str, Any]]) -> Dict[str, int]:
    counts = {"available": 0, "on_call": 0, "acw": 0}
    for row in presence:
        status = row.get("status")
        if status in counts:
            counts[status] += 1
    return counts


async def _build_team_queue_breakdown(
    session: AsyncSession,
    tenant_id: uuid.UUID,
    date_from: datetime,
    date_to: datetime,
    allowed_bu_ids: Optional[Set[uuid.UUID]] = None,
) -> List[Dict[str, Any]]:
    queued_cond = _waiting_in_queue_sql()
    bridged_cond = _on_call_sql()
    team_expr = func.coalesce(Interaction.team_name, Agent.team_name, "Unassigned")
    stmt = (
        select(
            team_expr.label("team_name"),
            func.sum(case((queued_cond, 1), else_=0)).label("queued"),
            func.sum(case((bridged_cond, 1), else_=0)).label("bridged"),
        )
        .select_from(Interaction)
        .outerjoin(
            Agent,
            and_(
                Agent.tenant_id == Interaction.tenant_id,
                Agent.connector_id == Interaction.connector_id,
                Agent.external_id == Interaction.agent_id,
            ),
        )
        .where(
            *_ix_scope(tenant_id, allowed_bu_ids),
            Interaction.started_at >= date_from,
            Interaction.started_at < date_to,
            Interaction.direction == "inbound",
        )
        .group_by(team_expr)
        .order_by(team_expr)
    )
    rows = (await session.execute(stmt)).mappings().all()
    return [
        {
            "team_name": str(r["team_name"]),
            "queued": int(r["queued"] or 0),
            "bridged": int(r["bridged"] or 0),
        }
        for r in rows
        if int(r["queued"] or 0) > 0 or int(r["bridged"] or 0) > 0
    ]


async def _build_hourly_volume(
    session: AsyncSession,
    tenant_id: uuid.UUID,
    date_from: datetime,
    date_to: datetime,
    tz_name: str,
    allowed_bu_ids: Optional[Set[uuid.UUID]] = None,
) -> List[Dict[str, Any]]:
    dialect = session.bind.dialect.name
    if dialect == "postgresql":
        hour_expr = func.extract("hour", func.timezone(tz_name, Interaction.started_at)).label("hour")
    else:
        hour_expr = func.cast(func.strftime("%H", Interaction.started_at), Integer).label("hour")

    stmt = (
        select(hour_expr, func.count().label("count"))
        .where(
            *_ix_scope(tenant_id, allowed_bu_ids),
            Interaction.started_at >= date_from,
            Interaction.started_at < date_to,
        )
        .group_by(hour_expr)
        .order_by(hour_expr)
    )
    rows = (await session.execute(stmt)).all()
    by_hour = {int(h): int(c) for h, c in rows if h is not None}
    return [{"hour": h, "label": f"{h:02d}:00", "count": by_hour.get(h, 0)} for h in range(24)]


async def _build_hours_breakdown(
    session: AsyncSession,
    tenant_id: uuid.UUID,
    date_from: datetime,
    date_to: datetime,
    tz_name: str,
    business_start: int,
    business_end: int,
    allowed_bu_ids: Optional[Set[uuid.UUID]] = None,
) -> Dict[str, Any]:
    stmt = select(Interaction.started_at).where(
        *_ix_scope(tenant_id, allowed_bu_ids),
        Interaction.started_at >= date_from,
        Interaction.started_at < date_to,
    )
    timestamps = (await session.execute(stmt)).scalars().all()
    try:
        tz = ZoneInfo(tz_name)
    except Exception:
        tz = timezone.utc

    business = 0
    outside = 0
    weekend = 0
    for ts in timestamps:
        if ts is None:
            continue
        local = ts.astimezone(tz)
        if local.weekday() >= 5:
            weekend += 1
        elif business_start <= local.hour < business_end:
            business += 1
        else:
            outside += 1
    total = business + outside + weekend or 1
    return {
        "business_hours": business,
        "outside_hours": outside,
        "weekend": weekend,
        "business_hours_pct": round(business / total * 100, 1),
        "outside_hours_pct": round(outside / total * 100, 1),
        "weekend_pct": round(weekend / total * 100, 1),
        "business_hours_start": business_start,
        "business_hours_end": business_end,
    }


async def _build_sla_bands(
    session: AsyncSession,
    tenant_id: uuid.UUID,
    date_from: datetime,
    date_to: datetime,
    fallback_sla_seconds: int,
    sla_percent: float,
    calls_offered: int,
    short_abandoned: int,
    allowed_bu_ids: Optional[Set[uuid.UUID]] = None,
) -> Dict[str, Any]:
    sla_sec = _effective_sla_seconds(fallback_sla_seconds)
    borderline_cap = sla_sec + func.greatest(10, sla_sec / 2)
    inbound = Interaction.direction == "inbound"
    met_cond = and_(
        inbound,
        Interaction.answered_at.isnot(None),
        Interaction.queue_time_seconds.isnot(None),
        Interaction.queue_time_seconds <= sla_sec,
    )
    borderline_cond = and_(
        inbound,
        Interaction.answered_at.isnot(None),
        Interaction.queue_time_seconds.isnot(None),
        Interaction.queue_time_seconds > sla_sec,
        Interaction.queue_time_seconds <= borderline_cap,
    )
    missed_cond = and_(
        inbound,
        Interaction.answered_at.isnot(None),
        Interaction.queue_time_seconds.isnot(None),
        Interaction.queue_time_seconds > borderline_cap,
    )
    base = (
        *_ix_scope(tenant_id, allowed_bu_ids),
        Interaction.started_at >= date_from,
        Interaction.started_at < date_to,
    )
    agg = (
        await session.execute(
            select(
                func.sum(case((met_cond, 1), else_=0)).label("met"),
                func.sum(case((borderline_cond, 1), else_=0)).label("borderline"),
                func.sum(case((missed_cond, 1), else_=0)).label("missed"),
            )
            .select_from(Interaction)
            .outerjoin(Queue, _queue_join())
            .where(*base)
        )
    ).mappings().one()

    met = int(agg["met"] or 0)
    borderline = int(agg["borderline"] or 0)
    missed = int(agg["missed"] or 0)
    eligible = max(calls_offered - short_abandoned, 0)
    denom = eligible if eligible > 0 else max(met + borderline + missed, 1)

    def band(count: int) -> Dict[str, Any]:
        return {"count": count, "percent": round(count / denom * 100, 1)}

    return {
        "met": band(met),
        "borderline": band(borderline),
        "missed": band(missed),
        "target_seconds": fallback_sla_seconds,
        "target_percent": sla_percent,
        "borderline_cap_seconds": fallback_sla_seconds + max(10, int(fallback_sla_seconds * 0.5)),
        "per_queue_targets": True,
    }


async def _build_live_snapshot(
    session: AsyncSession,
    tenant_id: uuid.UUID,
    date_from: datetime,
    date_to: datetime,
    *,
    user: Any = None,
    allowed_bu_ids: Optional[Set[uuid.UUID]] = None,
) -> Dict[str, Any]:
    """Live dashboard snapshot. Tenant-wide by default; with ``user`` and ``allowed_bu_ids``
    (a BU-restricted viewer) every figure is limited to that viewer's business units."""
    metrics_engine = MetricsEngine(session)
    filters = MetricFilters(date_from=date_from, date_to=date_to)

    total_today = await metrics_engine.compute("total_interactions", tenant_id, filters, user=user)
    abandon_rate_today = await metrics_engine.compute("abandon_rate", tenant_id, filters, user=user)
    avg_handle_time_today = await metrics_engine.compute("avg_handle_time", tenant_id, filters, user=user)

    active_stmt = (
        select(func.count())
        .select_from(Interaction)
        .where(
            *_ix_scope(tenant_id, allowed_bu_ids),
            Interaction.started_at >= date_from,
            Interaction.started_at < date_to,
            Interaction.ended_at.is_(None),
        )
    )
    active_now = float((await session.execute(active_stmt)).scalar_one() or 0)

    rt_settings = await _load_tenant_realtime_settings(session, tenant_id)
    short_abandon_threshold = int(rt_settings["short_abandon_threshold"])
    realtime_sla_seconds = int(rt_settings["realtime_sla_seconds"])
    realtime_sla_percent = float(rt_settings["realtime_sla_percent"])
    _sl_tenant = await session.get(Tenant, tenant_id)
    sl_method = tenant_default_method((_sl_tenant.settings or {}) if _sl_tenant else {})

    queue_join = _queue_join()

    dialect = session.bind.dialect.name
    if dialect == "sqlite":
        longest_wait_expr = func.max(
            case(
                (_waiting_in_queue_sql(), Interaction.queue_time_seconds),
                else_=0,
            )
        ).label("longest_wait")
    else:
        longest_wait_expr = func.max(
            case(
                (
                    _waiting_in_queue_sql(),
                    func.extract("epoch", func.now() - Interaction.started_at),
                ),
                else_=0,
            )
        ).label("longest_wait")

    queue_stmt = (
        select(
            Interaction.queue_id.label("queue_id"),
            func.max(Interaction.queue_name).label("queue_name"),
            func.max(Queue.sla_target_seconds).label("sla_target_seconds"),
            func.max(Queue.sla_target_percent).label("sla_target_percent"),
            func.max(Queue.short_abandon_seconds).label("short_abandon_seconds"),
            func.sum(
                case(
                    (_waiting_in_queue_sql(), 1),
                    else_=0,
                )
            ).label("waiting"),
            longest_wait_expr,
            *[
                v.label(f"sl_{k}")
                for k, v in sl_sums(
                    _effective_sla_seconds(realtime_sla_seconds),
                    _effective_short_abandon_seconds(short_abandon_threshold),
                ).items()
            ],
            # Agents currently connected to a contact from this queue, not every agent seen today.
            func.count(func.distinct(case((_on_call_sql(), Interaction.agent_id), else_=None))).label("agents_on_call"),
        )
        .select_from(Interaction)
        .outerjoin(Queue, queue_join)
        .where(
            *_ix_scope(tenant_id, allowed_bu_ids),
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
        q_sl = {
            m: (0.0 if v is None else min(round(v, 1), 100.0))
            for m, v in sl_all_methods(
                float(q["sl_met"] or 0), float(q["sl_answered"] or 0), float(q["sl_offered"] or 0), float(q["sl_short"] or 0)
            ).items()
        }
        queues.append(
            {
                "queue_id": str(q["queue_id"]),
                "queue_name": q["queue_name"] or str(q["queue_id"]),
                "waiting": int(q["waiting"] or 0),
                "longest_wait": int(q["longest_wait"] or 0),
                "sla_pct": q_sl[sl_method],
                **{f"sla_pct__{m}": v for m, v in q_sl.items()},
                "sla_target_seconds": int(q["sla_target_seconds"] or realtime_sla_seconds),
                "sla_target_percent": float(q["sla_target_percent"] or realtime_sla_percent),
                "short_abandon_seconds": int(q["short_abandon_seconds"] or short_abandon_threshold),
                "agents_on_call": int(q["agents_on_call"] or 0),
            }
        )

    feed_stmt = (
        select(Interaction)
        .where(
            *_ix_scope(tenant_id, allowed_bu_ids),
            Interaction.started_at >= date_from,
            Interaction.started_at < date_to,
        )
        .order_by(Interaction.started_at.desc())
        .limit(20)
    )
    feed_rows = (await session.execute(feed_stmt)).scalars().all()
    feed = [_feed_row_from_interaction(r) for r in feed_rows]

    agent_cap: int | None = None
    try:
        from app.services.simulation_engine import SimulationEngine

        sim = SimulationEngine.get(tenant_id)
        if sim is not None:
            agent_cap = sim.config.active_agents_override
    except Exception:
        agent_cap = None

    agents_presence = await _build_agents_presence(
        session, tenant_id, agent_cap=agent_cap, allowed_bu_ids=allowed_bu_ids, since=date_from
    )
    agent_status_counts = _agent_status_counts(agents_presence)
    agents_enabled = len(agents_presence)
    agents_available = agent_status_counts["available"]
    agents_occupied_approx = agent_status_counts["on_call"]
    agents_in_acw_approx = agent_status_counts["acw"]

    today_filters = (
        *_ix_scope(tenant_id, allowed_bu_ids),
        Interaction.started_at >= date_from,
        Interaction.started_at < date_to,
    )

    short_abandon_sec = _effective_short_abandon_seconds(short_abandon_threshold)
    short_abandon_cond = and_(
        Interaction.direction == "inbound",
        Interaction.abandoned.is_(True),
        Interaction.queue_time_seconds.isnot(None),
        Interaction.queue_time_seconds <= short_abandon_sec,
    )
    true_abandon_cond = and_(
        Interaction.direction == "inbound",
        Interaction.abandoned.is_(True),
        Interaction.queue_time_seconds.isnot(None),
        Interaction.queue_time_seconds > short_abandon_sec,
    )
    sla_sec = _effective_sla_seconds(realtime_sla_seconds)
    sla_answered_cond = and_(
        Interaction.direction == "inbound",
        Interaction.answered_at.isnot(None),
        Interaction.queue_time_seconds.isnot(None),
        Interaction.queue_time_seconds <= sla_sec,
    )

    # Answered and ASA use the same population as offered (inbound), so answered <= offered.
    inbound_answered = and_(Interaction.direction == "inbound", Interaction.answered_at.isnot(None))
    agg_stmt = (
        select(
            func.sum(case((Interaction.direction == "inbound", 1), else_=0)).label("calls_offered"),
            func.sum(case((inbound_answered, 1), else_=0)).label("calls_answered"),
            func.sum(case((short_abandon_cond, 1), else_=0)).label("short_abandoned"),
            func.sum(case((true_abandon_cond, 1), else_=0)).label("true_abandoned"),
            func.avg(
                case(
                    (inbound_answered, Interaction.queue_time_seconds),
                    else_=None,
                )
            ).label("avg_speed_of_answer"),
            func.max(case((true_abandon_cond, Interaction.queue_time_seconds), else_=None)).label("max_abandon_wait"),
            func.sum(case((sla_answered_cond, 1), else_=0)).label("sla_calls_answered"),
            # Service Level components. Live: per-queue target, else the tenant live target.
            *[v.label(f"live_{k}") for k, v in sl_sums(sla_sec, short_abandon_sec).items()],
            # SLA Today: per-queue target only (contacts on a synced queue), as in reports.
            *[v.label(f"hist_{k}") for k, v in sl_sums(Queue.sla_target_seconds, Queue.short_abandon_seconds).items()],
        )
        .select_from(Interaction)
        .outerjoin(Queue, queue_join)
        .where(*today_filters)
    )
    agg = (await session.execute(agg_stmt)).mappings().one()

    calls_offered = int(agg["calls_offered"] or 0)
    calls_answered = int(agg["calls_answered"] or 0)
    short_abandoned = int(agg["short_abandoned"] or 0)
    true_abandoned = int(agg["true_abandoned"] or 0)
    sla_calls_answered = int(agg["sla_calls_answered"] or 0)


    def _sl_family(prefix: str) -> dict[str, float]:
        parts = {k: float(agg[f"{prefix}_{k}"] or 0) for k in ("met", "answered", "offered", "short")}
        out: dict[str, float] = {}
        for method, value in sl_all_methods(parts["met"], parts["answered"], parts["offered"], parts["short"]).items():
            out[method] = 0.0 if value is None else min(round(value, 1), 100.0)
        return out

    live_sl = _sl_family("live")
    hist_sl = _sl_family("hist")
    service_level_realtime = live_sl[sl_method]
    sla_today = hist_sl[sl_method]

    true_abandon_denominator = calls_offered - short_abandoned
    if true_abandon_denominator > 0:
        true_abandon_rate = round(true_abandoned / true_abandon_denominator * 100.0, 1)
    else:
        true_abandon_rate = 0.0

    avg_speed_raw = agg["avg_speed_of_answer"]
    avg_speed_of_answer = round(float(avg_speed_raw)) if avg_speed_raw is not None else 0

    max_abandon_raw = agg["max_abandon_wait"]
    max_abandon_wait: int | None = int(max_abandon_raw) if max_abandon_raw is not None and true_abandoned > 0 else None

    tenant_row = await session.get(Tenant, tenant_id)
    tz_name = tenant_row.timezone if tenant_row and tenant_row.timezone else "UTC"
    tenant_settings = (tenant_row.settings or {}) if tenant_row else {}
    business_start = int(tenant_settings.get("business_hours_start") or 8)
    business_end = int(tenant_settings.get("business_hours_end") or 18)

    queued_now = sum(int(q["waiting"]) for q in queues)

    team_queue_breakdown = await _build_team_queue_breakdown(
        session, tenant_id, date_from, date_to, allowed_bu_ids=allowed_bu_ids
    )
    hourly_volume = await _build_hourly_volume(
        session, tenant_id, date_from, date_to, tz_name, allowed_bu_ids=allowed_bu_ids
    )
    hours_breakdown = await _build_hours_breakdown(
        session, tenant_id, date_from, date_to, tz_name, business_start, business_end,
        allowed_bu_ids=allowed_bu_ids,
    )
    sla_bands = await _build_sla_bands(
        session,
        tenant_id,
        date_from,
        date_to,
        realtime_sla_seconds,
        realtime_sla_percent,
        calls_offered,
        short_abandoned,
        allowed_bu_ids=allowed_bu_ids,
    )

    return {
        "kpis": {
            "total_today": float(total_today),
            "active_now": active_now,
            "abandon_rate_today": float(abandon_rate_today),
            "avg_handle_time_today": float(avg_handle_time_today),
            "sla_today": float(sla_today),
            "agents_available": float(agents_available),
            "calls_offered": float(calls_offered),
            "calls_answered": float(calls_answered),
            "short_abandoned": float(short_abandoned),
            "true_abandoned": float(true_abandoned),
            "true_abandon_rate": float(true_abandon_rate),
            "avg_speed_of_answer": float(avg_speed_of_answer),
            "max_abandon_wait": max_abandon_wait,
            "service_level_realtime": float(service_level_realtime),
            "sla_calls_answered": float(sla_calls_answered),
            # Every Service Level calculation, so each view can show the one its user selected.
            "service_level_method": sl_method,
            **{f"service_level_realtime__{m}": v for m, v in live_sl.items()},
            **{f"sla_today__{m}": v for m, v in hist_sl.items()},
            "agents_occupied_approx": float(agents_occupied_approx),
            "agents_in_acw_approx": float(agents_in_acw_approx),
            "realtime_sla_seconds": realtime_sla_seconds,
            "realtime_sla_percent": realtime_sla_percent,
            "short_abandon_threshold": short_abandon_threshold,
            "queued_now": float(queued_now),
            "agents_enabled": float(agents_enabled),
        },
        "queues": queues,
        "feed": feed,
        "agents_presence": agents_presence,
        "team_queue_breakdown": team_queue_breakdown,
        "hourly_volume": hourly_volume,
        "hours_breakdown": hours_breakdown,
        "sla_bands": sla_bands,
        "snapshot_at": datetime.now(timezone.utc).isoformat(),
    }


def _bu_snapshot_key(tenant_id: uuid.UUID, allowed_bu_ids: Set[uuid.UUID]) -> str:
    digest = hashlib.sha1(",".join(sorted(str(b) for b in allowed_bu_ids)).encode()).hexdigest()[:16]
    return f"tenant:{tenant_id}:live:snapshot:bu:{digest}"


async def allowed_live_bu_ids(session: AsyncSession, user: Any) -> Optional[Set[uuid.UUID]]:
    """None for viewers who see the whole tenant; otherwise their BUs plus active descendants."""
    bu = BUAccessService()
    if bu.is_unrestricted(user):
        return None
    return await bu.expand_with_descendants(session, tenant_id=user.tenant_id, bu_ids=bu.get_user_bu_ids(user))


async def get_live_snapshot_for_user(session: AsyncSession, redis: Any, user: Any) -> Dict[str, Any]:
    """The live snapshot this user may see.

    Unrestricted users get the tenant snapshot as published. BU-restricted users get a snapshot
    built from their BUs only; it is cached in Redis per BU set and rebuilt whenever the tenant
    snapshot changes, so N restricted viewers of the same BUs cost one rebuild per update.
    """
    realtime = RealtimeService(redis)
    tenant_snapshot = await realtime.get_live_snapshot(user.tenant_id)
    allowed = await allowed_live_bu_ids(session, user)
    if allowed is None:
        return tenant_snapshot

    source = tenant_snapshot.get("snapshot_at") if tenant_snapshot else None
    key = _bu_snapshot_key(user.tenant_id, allowed)
    cached_raw = await redis.get(key)
    if cached_raw:
        cached = json.loads(cached_raw.decode("utf-8") if isinstance(cached_raw, bytes) else cached_raw)
        if cached.get("source_snapshot_at") == source:
            return cached["snapshot"]

    date_from, date_to = await _tenant_day_bounds(session, user.tenant_id, datetime.now(timezone.utc))
    snapshot = await _build_live_snapshot(
        session, user.tenant_id, date_from, date_to, user=user, allowed_bu_ids=allowed
    )
    # Without a tenant snapshot to key on, keep the scoped one only briefly.
    await redis.set(
        key,
        json.dumps({"source_snapshot_at": source, "snapshot": snapshot}, default=str),
        ex=300 if source else 15,
    )
    return snapshot


async def interaction_in_bus(
    session: AsyncSession,
    tenant_id: uuid.UUID,
    payload: Dict[str, Any],
    allowed_bu_ids: Set[uuid.UUID],
) -> bool:
    """Whether a new_interaction event is visible to a viewer limited to ``allowed_bu_ids``.

    Same rule as ``interaction_bu_condition``: an agent's contact belongs to the
    agent's BU; a contact with no agent belongs to its queue's BU.
    """
    allowed = list(allowed_bu_ids)
    agent_id = payload.get("agent_id")
    if agent_id:
        stmt = select(Agent.external_id).where(
            Agent.tenant_id == tenant_id,
            Agent.external_id == str(agent_id),
            Agent.bu_id.in_(allowed),
        )
    elif payload.get("queue_id"):
        stmt = select(Queue.external_id).where(
            Queue.tenant_id == tenant_id,
            Queue.external_id == str(payload["queue_id"]),
            Queue.bu_id.in_(allowed),
        )
    else:
        return False
    return (await session.execute(stmt.limit(1))).first() is not None


async def recompute_tenant_live(tenant_id: uuid.UUID, *, new_interaction: Dict[str, Any] | None = None) -> None:
    settings = get_settings()
    engine = create_engine_from_settings(settings)
    session_factory = create_session_factory(engine)
    redis = await create_redis_from_settings(settings)
    realtime = RealtimeService(redis)

    try:
        now = datetime.now(timezone.utc)

        async with session_factory() as session:
            date_from, date_to = await _tenant_day_bounds(session, tenant_id, now)
            await session.execute(delete(MetricsCache).where(MetricsCache.tenant_id == tenant_id))
            await session.commit()

            snapshot_payload = await _build_live_snapshot(session, tenant_id, date_from, date_to)

            await realtime.set_live_snapshot(tenant_id, snapshot_payload, ttl_seconds=300)
            await realtime.publish_update(tenant_id, event_type="snapshot", payload=snapshot_payload)
            await realtime.publish_update(
                tenant_id, event_type="kpi_update", payload={"kpis": snapshot_payload["kpis"]}
            )
            if new_interaction is not None:
                await realtime.publish_update(
                    tenant_id, event_type="new_interaction", payload=new_interaction
                )
    finally:
        await redis.close()


async def reset_tenant_live_data(tenant_id: uuid.UUID) -> int:
    """Delete today's interactions for the tenant and publish a zeroed live snapshot."""
    settings = get_settings()
    engine = create_engine_from_settings(settings)
    session_factory = create_session_factory(engine)
    redis = await create_redis_from_settings(settings)
    realtime = RealtimeService(redis)

    try:
        now = datetime.now(timezone.utc)
        async with session_factory() as session:
            date_from, date_to = await _tenant_day_bounds(session, tenant_id, now)
            result = await session.execute(
                delete(Interaction).where(
                    Interaction.tenant_id == tenant_id,
                    Interaction.started_at >= date_from,
                    Interaction.started_at < date_to,
                )
            )
            deleted = int(result.rowcount or 0)
            await session.execute(delete(MetricsCache).where(MetricsCache.tenant_id == tenant_id))
            await session.commit()

            snapshot_payload = await _build_live_snapshot(session, tenant_id, date_from, date_to)
            await realtime.set_live_snapshot(tenant_id, snapshot_payload, ttl_seconds=300)
            await realtime.publish_update(tenant_id, event_type="snapshot", payload=snapshot_payload)
            await realtime.publish_update(
                tenant_id, event_type="kpi_update", payload={"kpis": snapshot_payload["kpis"]}
            )
        return deleted
    finally:
        await redis.close()
