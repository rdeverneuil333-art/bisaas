from __future__ import annotations

import base64
import json
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple

from fastapi import HTTPException, status
from sqlalchemy import Integer, and_, cast, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Interaction, Queue, SavedReport, User as UserModel
from app.metrics.definitions import (
    OUTCOME_COUNT_METRICS,
    OUTCOME_RATE_METRICS,
    counted_abandon_condition,
    dial_condition,
    dial_outcome_condition,
    escalated_condition,
    live_contact_condition,
    short_abandon_condition,
    short_abandon_threshold,
)
from app.metrics.service_level import sl_conditions
from app.metrics.catalog import METRIC_BY_ID
from app.services.tenant_time import LocalTime, tenant_zone_name, zone
from app.services.bu_access_service import BUAccessService
from app.services.report_service import (
    CATEGORICAL_DIMENSIONS,
    TIME_DIMENSIONS,
    VALID_TREND_INTERVALS,
    _apply_report_filters,
    _bucket_expression,
    _get_date_range_from_report,
    _metric_header_label,
    _queue_join,
)

BLOCKED_GROUP_BY = frozenset({"disposition", "campaign"})

NON_DRILLABLE_METRICS = frozenset(
    {
        "agent_occupancy",
        "nps_score",
        "handle_time_distribution",
        "csat_distribution",
        "channel_distribution",
        "disposition_distribution",
        "top_dispositions",
        "disposition_by_agent",
        "disposition_by_queue",
        "repeat_contact_by_queue",
        "repeat_contact_by_channel",
        "agent_ranking",
        "volume_trend",
        "aht_trend",
        "abandon_rate_trend",
        "sla_trend",
        "csat_trend",
        "fcr_trend",
        "repeat_contact_rate_trend",
        "volume_heatmap",
        "aht_heatmap",
        "abandon_heatmap",
        "service_level",
        "sla_compliance",
        "avg_interactions_per_agent",
        "list_penetration",
        "conversion_rate",
    }
)


COMPLETED_PREDICATE = and_(Interaction.abandoned.is_(False), Interaction.ended_at.isnot(None))
ANSWERED_PREDICATE = Interaction.answered_at.isnot(None)


def _encode_cursor(started_at: datetime, interaction_id: uuid.UUID) -> str:
    payload = {"started_at": started_at.isoformat(), "interaction_id": str(interaction_id)}
    return base64.urlsafe_b64encode(json.dumps(payload).encode("utf-8")).decode("utf-8")


def _decode_cursor(cursor: str) -> Tuple[datetime, uuid.UUID]:
    try:
        raw = base64.urlsafe_b64decode(cursor.encode("utf-8")).decode("utf-8")
        decoded = json.loads(raw)
        started_at = datetime.fromisoformat(decoded["started_at"])
        interaction_id = uuid.UUID(decoded["interaction_id"])
        return started_at, interaction_id
    except (ValueError, KeyError, json.JSONDecodeError) as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Invalid cursor") from exc


def _normalize_metric_id(metric_id: str) -> str:
    if metric_id.endswith("_previous"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Drill-down is not available for previous-period comparison columns.",
        )
    if metric_id.endswith("_change_pct"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Drill-down is not available for change-percentage columns.",
        )
    if metric_id not in METRIC_BY_ID:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Unknown metric: {metric_id}")
    return metric_id


def _metric_drilldown_blocked_reason(metric_id: str) -> Optional[str]:
    definition = METRIC_BY_ID[metric_id]
    if metric_id in NON_DRILLABLE_METRICS:
        return "This metric does not map to a discrete set of interaction records."
    if definition.distribution or definition.unit in {"distribution", "trend", "heatmap", "list"}:
        return "Distribution, trend, and list metrics do not support drill-down."
    if definition.engine_only and metric_id not in {
        "short_abandoned_count",
        "true_abandoned_count",
        "true_abandon_rate",
        "max_abandon_wait",
    }:
        return "This metric is computed without a direct interaction subset."
    return None


async def _tenant_short_abandon_seconds(session: AsyncSession, tenant_id: uuid.UUID) -> int:
    from app.db.models import Tenant

    tenant = await session.get(Tenant, tenant_id)
    settings = (tenant.settings or {}) if tenant else {}
    return int(settings.get("short_abandon_seconds") or 10)


def _metric_predicate(metric_id: str, short_abandon_seconds: Any, needs_queue: bool) -> Any:
    if metric_id in {"total_interactions", "calls_offered"}:
        return True
    if metric_id == "inbound_count":
        return Interaction.direction == "inbound"
    if metric_id == "outbound_count":
        return Interaction.direction == "outbound"
    if metric_id == "completed_count":
        return COMPLETED_PREDICATE
    if metric_id == "abandoned_count":
        return and_(Interaction.direction == "inbound", Interaction.abandoned.is_(True))
    if metric_id in {"abandon_rate", "true_abandoned_count", "true_abandon_rate", "max_abandon_wait"}:
        # The calls Abandon Rate counts: inbound abandons longer than the short threshold.
        return counted_abandon_condition(short_abandon_seconds)
    if metric_id == "transfer_count":
        return Interaction.transferred.is_(True)
    if metric_id == "transfer_rate":
        return Interaction.transferred.is_(True)
    if metric_id == "voicemail_count":
        return Interaction.voicemail.is_(True)
    if metric_id == "voicemail_rate":
        return Interaction.voicemail.is_(True)
    if metric_id in {"repeat_contact_count", "repeat_contact_rate"}:
        return Interaction.repeat_contact.is_(True)
    if metric_id in {"contacts_reached", "contact_rate"}:
        return live_contact_condition()
    if metric_id in {"calls_answered", "answer_rate"}:
        return ANSWERED_PREDICATE
    if metric_id == "unanswered_count":
        return and_(Interaction.direction == "inbound", Interaction.answered_at.is_(None))
    if metric_id in {
        "avg_handle_time",
        "avg_talk_time",
        "avg_hold_time",
        "avg_wrap_time",
        "avg_outbound_handle_time",
    }:
        return COMPLETED_PREDICATE
    if metric_id in {"avg_queue_time", "avg_speed_of_answer", "avg_ring_time", "longest_wait_time"}:
        return ANSWERED_PREDICATE
    if metric_id == "fcr_rate":
        return Interaction.fcr.is_(True)
    if metric_id == "escalation_rate":
        return escalated_condition()
    if metric_id in {"csat_avg", "agent_csat_avg", "csat_response_count", "survey_response_rate"}:
        return Interaction.csat_score.isnot(None)
    if metric_id in {"nps_avg", "nps_response_count"}:
        return Interaction.nps_score.isnot(None)
    if metric_id == "nps_promoters":
        return and_(Interaction.nps_score.isnot(None), Interaction.nps_score >= 9)
    if metric_id == "nps_passives":
        return and_(Interaction.nps_score.isnot(None), Interaction.nps_score >= 7, Interaction.nps_score <= 8)
    if metric_id == "nps_detractors":
        return and_(Interaction.nps_score.isnot(None), Interaction.nps_score <= 6)
    if metric_id == "unique_agent_count":
        return Interaction.agent_id.isnot(None)
    if metric_id == "voice_count":
        return Interaction.channel == "voice"
    if metric_id == "chat_count":
        return Interaction.channel == "chat"
    if metric_id == "email_count":
        return Interaction.channel == "email"
    if metric_id == "sms_count":
        return Interaction.channel == "sms"
    if metric_id == "total_dials":
        return dial_condition()
    if metric_id == "right_party_contacts":
        return and_(dial_condition(), Interaction.right_party_contact.is_(True))
    if metric_id == "right_party_contact_rate":
        return and_(dial_condition(), Interaction.right_party_contact.is_(True))
    if metric_id == "outbound_voicemail_rate":
        return and_(dial_condition(), Interaction.voicemail.is_(True))
    if metric_id in OUTCOME_RATE_METRICS:
        return dial_outcome_condition(OUTCOME_RATE_METRICS[metric_id])
    if metric_id in OUTCOME_COUNT_METRICS:
        return dial_outcome_condition(OUTCOME_COUNT_METRICS[metric_id])
    if metric_id in {"throughput_per_hour", "contacts_per_hour"}:
        return COMPLETED_PREDICATE
    if metric_id == "dials_per_hour":
        return dial_condition()
    if metric_id == "sla_met_count" and needs_queue:
        return sl_conditions(Queue.sla_target_seconds, Queue.short_abandon_seconds)["met"]
    if metric_id == "sla_breached_count" and needs_queue:
        return and_(
            sl_conditions(Queue.sla_target_seconds, Queue.short_abandon_seconds)["answered"],
            Interaction.queue_time_seconds > Queue.sla_target_seconds,
        )
    if metric_id == "short_abandoned_count":
        return short_abandon_condition(short_abandon_seconds)
    raise HTTPException(
        status_code=status.HTTP_400_BAD_REQUEST,
        detail=f"Drill-down is not supported for metric '{metric_id}'.",
    )


def _needs_queue_join(metric_id: str) -> bool:
    definition = METRIC_BY_ID.get(metric_id)
    return bool(definition and definition.requires_queue_join) or metric_id in {
        "sla_met_count",
        "sla_breached_count",
        # Abandon metrics use each queue's short-abandon threshold.
        "abandon_rate",
        "true_abandoned_count",
        "true_abandon_rate",
        "max_abandon_wait",
        "short_abandoned_count",
    }


def _parse_row_context(raw: Optional[str]) -> Dict[str, Any]:
    if not raw:
        return {}
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Invalid row JSON") from exc
    if not isinstance(parsed, dict):
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Row context must be a JSON object")
    return parsed


def _parse_datetime(value: Any) -> datetime:
    if isinstance(value, datetime):
        parsed = value
    else:
        text = str(value).replace("Z", "+00:00")
        if len(text) == 10:
            text = f"{text}T00:00:00+00:00"
        parsed = datetime.fromisoformat(text)
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed


def _bucket_time_range(
    bucket_key: str,
    interval: str,
    date_from: datetime,
    date_to: datetime,
    tz_name: str = "UTC",
) -> Tuple[datetime, datetime]:
    """Bucket keys are the start of a tenant-local bucket. Keys with an offset are
    absolute; keys without one (SQLite) are tenant-local wall-clock times."""
    interval = (interval or "hour").lower()
    text = str(bucket_key)

    if "T" in text or (len(text) >= 10 and text[4] == "-"):
        naive_text = text.replace("Z", "+00:00")
        if "T" not in naive_text and " " not in naive_text:
            naive_text = f"{naive_text}T00:00:00"
        parsed = datetime.fromisoformat(naive_text)
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=zone(tz_name))
        start = parsed.astimezone(timezone.utc)
    else:
        try:
            hour = int(float(text))
            start = date_from.replace(hour=hour, minute=0, second=0, microsecond=0)
            if start.tzinfo is None:
                start = start.replace(tzinfo=timezone.utc)
        except ValueError:
            start = date_from

    if interval == "30min":
        return start, min(start + timedelta(minutes=30), date_to)
    if interval == "hour":
        return start, min(start + timedelta(hours=1), date_to)
    if interval == "day":
        return start, min(start + timedelta(days=1), date_to)
    if interval == "week":
        return start, min(start + timedelta(weeks=1), date_to)
    return start, min(start + timedelta(hours=1), date_to)


def _apply_time_dimension_filter(stmt, group_by: str, dim_value: Any, session: AsyncSession, local: "LocalTime"):
    """Rows in the same tenant-local bucket the report row was grouped into."""
    dialect = session.bind.dialect.name
    if group_by == "hour":
        hour = int(float(str(dim_value)))
        return stmt.where(local.hour_of_day(Interaction.started_at) == hour)
    bucket = _bucket_expression(group_by, session, local)
    if bucket is None:
        return stmt
    if dialect == "sqlite":
        return stmt.where(bucket == str(dim_value))
    return stmt.where(bucket == _parse_datetime(dim_value))


def _apply_row_dimension_filters(
    stmt,
    config: Dict[str, Any],
    row_context: Dict[str, Any],
    session: AsyncSession,
    date_from: datetime,
    date_to: datetime,
    local: Optional["LocalTime"] = None,
):
    local = local or LocalTime(session.bind.dialect.name, "UTC")
    group_by = config.get("group_by")
    if group_by in BLOCKED_GROUP_BY:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Drill-down for disposition and campaign dimensions is unavailable until schema alignment is complete.",
        )

    if group_by in CATEGORICAL_DIMENSIONS and group_by not in BLOCKED_GROUP_BY:
        if group_by == "agent":
            agent_id = row_context.get("agent_id")
            if agent_id:
                stmt = stmt.where(Interaction.agent_id == str(agent_id))
        elif group_by == "queue":
            queue_id = row_context.get("queue_id")
            if queue_id:
                stmt = stmt.where(Interaction.queue_id == str(queue_id))
        elif group_by == "channel":
            channel = row_context.get("channel")
            if channel:
                stmt = stmt.where(Interaction.channel == str(channel))
        elif group_by == "team":
            team_id = row_context.get("team_id")
            team_name = row_context.get("team_name")
            if team_id:
                stmt = stmt.where(Interaction.team_id == str(team_id))
            elif team_name:
                stmt = stmt.where(Interaction.team_name == str(team_name))
    elif group_by in TIME_DIMENSIONS:
        dim_value = row_context.get(group_by)
        if dim_value is not None and dim_value != "":
            stmt = _apply_time_dimension_filter(stmt, group_by, dim_value, session, local)
    elif group_by in (None, "summary") and row_context.get("bucket"):
        interval = config.get("trend_interval") or "hour"
        if interval not in VALID_TREND_INTERVALS:
            interval = "hour"
        bucket_start, bucket_end = _bucket_time_range(
            str(row_context["bucket"]),
            interval,
            date_from,
            date_to,
            local.tz_name,
        )
        stmt = stmt.where(Interaction.started_at >= bucket_start, Interaction.started_at < bucket_end)

    series = row_context.get("series")
    if series and group_by in (None, "summary") and config.get("trend_interval"):
        stmt = stmt.where(
            or_(
                Interaction.queue_name == str(series),
                Interaction.queue_id == str(series),
                Interaction.agent_name == str(series),
            )
        )

    return stmt


def _build_context_label(
    report: SavedReport,
    metric_id: str,
    row_context: Dict[str, Any],
    date_from: datetime,
    date_to: datetime,
) -> str:
    config = report.config or {}
    parts: List[str] = [f"Metric: {_metric_header_label(metric_id)}"]
    parts.append(f"Date range: {date_from.date().isoformat()} to {date_to.date().isoformat()}")

    filters = config.get("filters") or {}
    if filters.get("queue_ids"):
        parts.append(f"Queues filtered: {len(filters['queue_ids'])} selected")
    if filters.get("agent_ids"):
        parts.append(f"Agents filtered: {len(filters['agent_ids'])} selected")

    group_by = config.get("group_by")
    if group_by == "agent" and row_context.get("agent_name"):
        parts.append(f"Agent: {row_context['agent_name']}")
    elif group_by == "queue" and row_context.get("queue_name"):
        parts.append(f"Queue: {row_context['queue_name']}")
    elif group_by == "channel" and row_context.get("channel"):
        parts.append(f"Channel: {row_context['channel']}")
    elif group_by == "team" and row_context.get("team_name"):
        parts.append(f"Team: {row_context['team_name']}")
    elif group_by in TIME_DIMENSIONS and row_context.get(group_by):
        parts.append(f"{group_by.title()}: {row_context[group_by]}")
    elif row_context.get("bucket"):
        parts.append(f"Bucket: {row_context['bucket']}")
        if row_context.get("series"):
            parts.append(f"Series: {row_context['series']}")

    return " · ".join(parts)


def _serialize_interaction(interaction: Interaction) -> Dict[str, Any]:
    return {
        "interaction_id": str(interaction.interaction_id),
        "started_at": interaction.started_at.isoformat() if interaction.started_at else None,
        "agent_name": interaction.agent_name,
        "agent_id": interaction.agent_id,
        "queue_name": interaction.queue_name,
        "queue_id": interaction.queue_id,
        "direction": interaction.direction,
        "channel": interaction.channel,
        "duration_seconds": interaction.duration_seconds,
        "talk_time_seconds": interaction.talk_time_seconds,
        "queue_time_seconds": interaction.queue_time_seconds,
        "wrap_time_seconds": interaction.wrap_time_seconds,
        "disposition_name": interaction.disposition_name,
        "abandoned": interaction.abandoned,
        "answered_at": interaction.answered_at.isoformat() if interaction.answered_at else None,
        "ended_at": interaction.ended_at.isoformat() if interaction.ended_at else None,
        "csat_score": interaction.csat_score,
        "nps_score": interaction.nps_score,
        "fcr": interaction.fcr,
        "team_name": interaction.team_name,
    }


async def get_report_drilldown(
    report: SavedReport,
    tenant_id: uuid.UUID,
    session: AsyncSession,
    user: UserModel,
    *,
    metric_id: str,
    row_json: Optional[str],
    limit: int,
    cursor: Optional[str],
) -> Dict[str, Any]:
    metric_id = _normalize_metric_id(metric_id)
    blocked = _metric_drilldown_blocked_reason(metric_id)
    if blocked:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=blocked)

    config = report.config or {}
    group_by = config.get("group_by")
    if group_by in BLOCKED_GROUP_BY:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Drill-down is unavailable for reports grouped by disposition or campaign until schema alignment is complete.",
        )

    row_context = _parse_row_context(row_json)
    date_from, date_to = _get_date_range_from_report(report)
    short_abandon = short_abandon_threshold(await _tenant_short_abandon_seconds(session, tenant_id))
    needs_queue = _needs_queue_join(metric_id)

    preds: List[Any] = []
    metric_pred = _metric_predicate(metric_id, short_abandon, needs_queue)
    if metric_pred is not True:
        preds.append(metric_pred)

    stmt = select(Interaction)
    if needs_queue:
        # Outer join: SLA predicates require a queue target themselves; abandons on an
        # unsynced queue fall back to the tenant threshold.
        stmt = stmt.select_from(Interaction).outerjoin(Queue, _queue_join())
    stmt = _apply_report_filters(stmt, tenant_id, date_from, date_to, config)
    local = LocalTime(session.bind.dialect.name, await tenant_zone_name(session, tenant_id), date_from)
    stmt = _apply_row_dimension_filters(stmt, config, row_context, session, date_from, date_to, local)
    if preds:
        stmt = stmt.where(*preds)

    if cursor:
        started_at_raw, interaction_id_raw = _decode_cursor(cursor)
        stmt = stmt.where(
            or_(
                Interaction.started_at < started_at_raw,
                and_(
                    Interaction.started_at == started_at_raw,
                    Interaction.interaction_id < interaction_id_raw,
                ),
            )
        )

    stmt = stmt.order_by(Interaction.started_at.desc(), Interaction.interaction_id.desc()).limit(limit + 1)
    stmt = await BUAccessService().apply_bu_filter(stmt, user, Interaction, session)
    rows = (await session.execute(stmt)).scalars().all()

    has_more = len(rows) > limit
    if has_more:
        rows = rows[:limit]
    next_cursor = None
    if has_more and rows:
        last = rows[-1]
        if last.started_at is not None:
            next_cursor = _encode_cursor(last.started_at, last.interaction_id)

    return {
        "metric": metric_id,
        "metric_label": _metric_header_label(metric_id),
        "context_label": _build_context_label(report, metric_id, row_context, date_from, date_to),
        "items": [_serialize_interaction(row) for row in rows],
        "next_cursor": next_cursor,
        "has_more": has_more,
    }
