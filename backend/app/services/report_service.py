from __future__ import annotations

import base64
import csv
import io
import json
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

import matplotlib

matplotlib.use("Agg")
import matplotlib.dates as mdates
import matplotlib.pyplot as plt

from sqlalchemy import and_, case, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Campaign, Interaction, Queue, SavedReport, Tenant
from app.metrics.catalog import METRIC_BY_ID, get_metric_label
from app.services.metrics_engine import MetricFilters, MetricsEngine
from app.services.bu_access_service import BUAccessService

NAVY = "#1A3A6B"
DISTRIBUTION_METRICS = frozenset(
    m.id for m in METRIC_BY_ID.values() if m.distribution
)
TIME_DIMENSIONS = frozenset({"date", "hour", "week", "month"})
CATEGORICAL_DIMENSIONS = frozenset({"agent", "queue", "channel", "team", "disposition", "campaign"})
GROUPED_DIMENSIONS = TIME_DIMENSIONS | CATEGORICAL_DIMENSIONS

DONUT_COLORS = ["#1A3A6B", "#2563eb", "#3b82f6", "#60a5fa", "#93c5fd", "#cbd5e1"]


def _get_date_range_from_report(report: SavedReport) -> Tuple[datetime, datetime]:
    dr = (report.config or {}).get("date_range") or {}
    date_from = dr.get("date_from")
    date_to = dr.get("date_to")
    if not date_from or not date_to:
        now = datetime.utcnow()
        return now.replace(microsecond=0), now.replace(microsecond=0)
    if isinstance(date_from, str):
        date_from_dt = datetime.fromisoformat(date_from.replace("Z", "+00:00"))
    else:
        date_from_dt = date_from
    if isinstance(date_to, str):
        date_to_dt = datetime.fromisoformat(date_to.replace("Z", "+00:00"))
    else:
        date_to_dt = date_to
    return date_from_dt, date_to_dt


def _format_date_range_subtitle(date_from: datetime, date_to: datetime) -> str:
    def fmt(d: datetime) -> str:
        return f"{d.day} {d.strftime('%b')} {d.year}"

    if date_from.date() == date_to.date():
        return fmt(date_from)
    return f"{fmt(date_from)} to {fmt(date_to)}"


def _metric_label(name: str) -> str:
    return get_metric_label(name)


def _report_filters(config: Dict[str, Any]) -> Dict[str, Any]:
    return config.get("filters") or {}


def _queue_join():
    return and_(
        Queue.tenant_id == Interaction.tenant_id,
        Queue.connector_id == Interaction.connector_id,
        Queue.external_id == Interaction.queue_id,
    )


def _previous_date_range(date_from: datetime, date_to: datetime) -> Tuple[datetime, datetime]:
    delta = date_to - date_from
    return date_from - delta, date_from


def _apply_report_filters(stmt, tenant_id, date_from: datetime, date_to: datetime, config: Dict[str, Any]):
    filters = _report_filters(config)
    stmt = stmt.where(
        Interaction.tenant_id == tenant_id,
        Interaction.started_at >= date_from,
        Interaction.started_at < date_to,
    )
    if filters.get("agent_ids"):
        stmt = stmt.where(Interaction.agent_id.in_(filters["agent_ids"]))
    if filters.get("queue_ids"):
        stmt = stmt.where(Interaction.queue_id.in_(filters["queue_ids"]))
    if filters.get("channels"):
        stmt = stmt.where(Interaction.channel.in_(filters["channels"]))
    if filters.get("connector_ids"):
        stmt = stmt.where(
            Interaction.connector_id.in_([uuid.UUID(c) for c in filters["connector_ids"]])
        )
    if filters.get("campaign_ids"):
        stmt = stmt.where(
            Interaction.campaign_id.in_([uuid.UUID(c) for c in filters["campaign_ids"]])
        )
    return stmt


def _metric_filters_from_config(
    date_from: datetime, date_to: datetime, config: Dict[str, Any]
) -> MetricFilters:
    raw = _report_filters(config)
    return MetricFilters(
        date_from=date_from,
        date_to=date_to,
        agent_ids=raw.get("agent_ids") or None,
        queue_ids=raw.get("queue_ids") or None,
        channels=raw.get("channels") or None,
        connector_ids=raw.get("connector_ids") or None,
        campaign_ids=raw.get("campaign_ids") or None,
    )


def _needs_queue_join(metric_names: List[str]) -> bool:
    return any(METRIC_BY_ID.get(name) and METRIC_BY_ID[name].requires_queue_join for name in metric_names)


def _category_label(row: Dict[str, Any], group_by: str) -> str:
    if group_by == "agent":
        return str(row.get("agent_name") or row.get("agent_id") or "Unknown")
    if group_by == "queue":
        return str(row.get("queue_name") or row.get("queue_id") or "Unknown")
    if group_by == "channel":
        return str(row.get("channel") or "Unknown")
    if group_by == "team":
        return str(row.get("team_name") or row.get("team") or "Unknown")
    if group_by == "disposition":
        return str(row.get("disposition_name") or row.get("disposition") or "Unknown")
    if group_by == "campaign":
        return str(row.get("campaign_name") or row.get("campaign_id") or "Unknown")
    return "Unknown"


def _row_timestamp(row: Dict[str, Any], group_by: str, date_from: datetime) -> str:
    if group_by in ("date", "week", "month"):
        raw = row.get(group_by) if group_by in row else row.get("date")
        if raw is None:
            return date_from.isoformat()
        if isinstance(raw, datetime):
            return raw.replace(hour=0, minute=0, second=0, microsecond=0).isoformat()
        text = str(raw)
        if "T" in text:
            return text
        return f"{text}T00:00:00"
    hour_raw = row.get("hour")
    hour = int(float(hour_raw)) if hour_raw is not None else 0
    base = date_from.replace(hour=hour, minute=0, second=0, microsecond=0)
    return base.isoformat()


def _numeric_metrics(metrics: List[str]) -> List[str]:
    cols = set(_metric_columns().keys())
    return [m for m in metrics if m in cols]


def _extract_donut_data(data: List[Dict[str, Any]], metric_name: str) -> List[Dict[str, Any]]:
    value_obj: Any = None
    if data and "metric" in data[0] and data[0].get("metric") == metric_name:
        value_obj = data[0].get("value")
    elif data and len(data) == 1:
        value_obj = data[0]

    if isinstance(value_obj, dict):
        if "scores" in value_obj and "values" in value_obj:
            return [
                {
                    "label": str(score),
                    "value": float(count),
                    "color": DONUT_COLORS[i % len(DONUT_COLORS)],
                }
                for i, (score, count) in enumerate(zip(value_obj["scores"], value_obj["values"]))
            ]
        if "buckets" in value_obj and "values" in value_obj:
            return [
                {
                    "label": str(label),
                    "value": float(count),
                    "color": DONUT_COLORS[i % len(DONUT_COLORS)],
                }
                for i, (label, count) in enumerate(zip(value_obj["buckets"], value_obj["values"]))
            ]

    if data and all("label" in r and "value" in r for r in data):
        return [
            {
                "label": str(r["label"]),
                "value": float(r["value"]),
                "color": str(r["color"]) if r.get("color") else DONUT_COLORS[i % len(DONUT_COLORS)],
            }
            for i, r in enumerate(data)
        ]
    return []


def build_chart_config(
    report: SavedReport,
    data: List[Dict[str, Any]],
    date_from: datetime,
    date_to: datetime,
) -> Optional[Dict[str, Any]]:
    config = report.config or {}
    metrics = config.get("metrics") or []
    group_by = config.get("group_by")
    subtitle = _format_date_range_subtitle(date_from, date_to)

    distribution_metric = next((m for m in metrics if m in DISTRIBUTION_METRICS), None)
    if distribution_metric:
        donut_data = _extract_donut_data(data, distribution_metric)
        return {
            "chart_type": "donut",
            "title": _metric_label(distribution_metric),
            "subtitle": subtitle,
            "x_label": "",
            "y_label": "Count",
            "data": donut_data,
            "series_count": 1,
        }

    if group_by is None and len(metrics) == 1:
        return {
            "chart_type": "none",
            "title": _metric_label(metrics[0]),
            "subtitle": subtitle,
            "x_label": "",
            "y_label": "",
            "data": [],
            "series_count": 0,
        }

    metric_names = _numeric_metrics(metrics)
    if not metric_names and data:
        skip = {"agent_id", "agent_name", "queue_id", "queue_name", "channel", "team_name", "team_id", "campaign_id", "campaign_name", "disposition_name", "date", "hour", "week", "month", "metric", "value"}
        metric_names = [k for k in data[0].keys() if k not in skip]

    if group_by in TIME_DIMENSIONS and data:
        line_data: List[Dict[str, Any]] = []
        for row in data:
            ts = _row_timestamp(row, group_by, date_from)
            for metric_name in metric_names:
                if metric_name not in row:
                    continue
                raw = row.get(metric_name)
                if raw is None:
                    continue
                line_data.append(
                    {
                        "timestamp": ts,
                        "value": float(raw),
                        "series": _metric_label(metric_name),
                    }
                )
        series_count = len({d["series"] for d in line_data})
        title = _metric_label(metric_names[0]) if len(metric_names) == 1 else "Trend by " + group_by.title()
        return {
            "chart_type": "line",
            "title": title,
            "subtitle": subtitle,
            "x_label": {"date": "Date", "hour": "Hour", "week": "Week", "month": "Month"}.get(group_by, group_by.title()),
            "y_label": _metric_label(metric_names[0]) if len(metric_names) == 1 else "Value",
            "data": line_data,
            "series_count": max(series_count, 1),
        }

    if group_by in CATEGORICAL_DIMENSIONS and data:
        bar_data: List[Dict[str, Any]] = []
        for row in data:
            label = _category_label(row, group_by)
            for metric_name in metric_names:
                if metric_name not in row:
                    continue
                raw = row.get(metric_name)
                if raw is None:
                    continue
                bar_data.append(
                    {
                        "label": label,
                        "value": float(raw),
                        "series": _metric_label(metric_name),
                    }
                )
        series_count = len({d["series"] for d in bar_data})
        title = _metric_label(metric_names[0]) if len(metric_names) == 1 else "Breakdown by " + group_by.title()
        return {
            "chart_type": "bar",
            "title": title,
            "subtitle": subtitle,
            "x_label": group_by.replace("_", " ").title(),
            "y_label": _metric_label(metric_names[0]) if len(metric_names) == 1 else "Value",
            "data": bar_data,
            "series_count": max(series_count, 1),
        }

    return {
        "chart_type": "none",
        "title": report.name or "Report",
        "subtitle": subtitle,
        "x_label": "",
        "y_label": "",
        "data": [],
        "series_count": 0,
    }


def _matplotlib_chart_png(chart_config: Optional[Dict[str, Any]]) -> Optional[str]:
    if not chart_config or chart_config.get("chart_type") in (None, "none"):
        return None

    chart_type = chart_config["chart_type"]
    data = chart_config.get("data") or []
    if not data:
        return None

    fig, ax = plt.subplots(figsize=(7, 3))

    if chart_type == "line":
        series_names = sorted({str(d.get("series", "default")) for d in data})
        for idx, series in enumerate(series_names):
            points = [d for d in data if str(d.get("series", "default")) == series]
            xs = [datetime.fromisoformat(str(p["timestamp"]).replace("Z", "+00:00")) for p in points]
            ys = [float(p["value"]) for p in points]
            color = NAVY if idx == 0 else plt.cm.Blues(0.45 + 0.15 * idx)
            ax.plot(xs, ys, marker="o", linewidth=2, color=color, label=series)
        ax.xaxis.set_major_formatter(mdates.DateFormatter("%d %b"))
        ax.grid(True, color="#e5e7eb", linestyle="-", linewidth=0.6)
        ax.set_xlabel(chart_config.get("x_label") or "")
        ax.set_ylabel(chart_config.get("y_label") or "")
        if len(series_names) > 1:
            ax.legend(fontsize=8)

    elif chart_type == "bar":
        if chart_config.get("series_count", 1) > 1:
            labels = sorted({str(d["label"]) for d in data})
            series_names = sorted({str(d.get("series", "default")) for d in data})
            import numpy as np

            x = np.arange(len(labels))
            width = 0.8 / max(len(series_names), 1)
            for idx, series in enumerate(series_names):
                vals = [
                    next(
                        (float(d["value"]) for d in data if str(d["label"]) == lab and str(d.get("series")) == series),
                        0.0,
                    )
                    for lab in labels
                ]
                ax.bar(x + idx * width, vals, width=width, label=series, color=NAVY if idx == 0 else "#3b82f6")
            ax.set_xticks(x + width * (len(series_names) - 1) / 2)
            ax.set_xticklabels(labels, rotation=45, ha="right")
            ax.legend(fontsize=8)
        else:
            seen: Dict[str, float] = {}
            for d in data:
                lab = str(d["label"])
                if lab not in seen:
                    seen[lab] = float(d["value"])
            labels = list(seen.keys())
            values = list(seen.values())
            horizontal = len(labels) > 8
            if horizontal:
                ax.barh(labels, values, color=NAVY)
            else:
                ax.bar(labels, values, color=NAVY)
                ax.tick_params(axis="x", rotation=45)
        ax.grid(True, axis="y" if len({str(d['label']) for d in data}) <= 8 else "x", color="#e5e7eb", linestyle="-", linewidth=0.6)
        ax.set_xlabel(chart_config.get("x_label") or "")
        ax.set_ylabel(chart_config.get("y_label") or "")

    elif chart_type == "donut":
        labels = [str(d["label"]) for d in data]
        values = [float(d["value"]) for d in data]
        colors = DONUT_COLORS[: len(labels)]
        wedges, texts, autotexts = ax.pie(
            values,
            labels=labels,
            autopct="%1.0f%%",
            startangle=90,
            colors=colors,
            pctdistance=0.75,
        )
        centre = plt.Circle((0, 0), 0.55, fc="white")
        ax.add_artist(centre)
        for t in autotexts:
            t.set_fontsize(8)
    else:
        plt.close(fig)
        return None

    ax.set_title(chart_config.get("title") or "", fontsize=12, color=NAVY, pad=10)
    fig.tight_layout()
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=150, bbox_inches="tight")
    plt.close(fig)
    buf.seek(0)
    return base64.b64encode(buf.read()).decode("utf-8")


async def run_report_with_chart(
    report: SavedReport,
    tenant_id,
    session: AsyncSession,
    *,
    user=None,
) -> Tuple[List[Dict[str, Any]], Optional[Dict[str, Any]]]:
    data = await run_report(report, tenant_id, session, user=user)
    date_from, date_to = _get_date_range_from_report(report)
    chart_config = build_chart_config(report, data, date_from, date_to)
    return data, chart_config


def _metric_columns(*, hours: float = 1.0) -> Dict[str, Any]:
    """SQL aggregate expressions aligned with MetricsEngine definitions."""
    count_all = func.count()
    answered = func.sum(case((Interaction.answered_at.isnot(None), 1), else_=0))
    abandoned = func.sum(case((Interaction.abandoned.is_(True), 1), else_=0))
    transferred = func.sum(case((Interaction.transferred.is_(True), 1), else_=0))
    voicemail = func.sum(case((Interaction.voicemail.is_(True), 1), else_=0))
    repeat = func.sum(case((Interaction.repeat_contact.is_(True), 1), else_=0))
    completed = func.sum(
        case((and_(Interaction.abandoned.is_(False), Interaction.ended_at.isnot(None)), 1), else_=0)
    )
    inbound = func.sum(case((Interaction.direction == "inbound", 1), else_=0))
    outbound = func.sum(case((Interaction.direction == "outbound", 1), else_=0))
    fcr_yes = func.sum(case((Interaction.fcr.is_(True), 1), else_=0))
    escalations = func.sum(case((Interaction.transfer_count > 1, 1), else_=0))
    outbound_answered = func.sum(
        case((and_(Interaction.direction == "outbound", Interaction.answered_at.isnot(None)), 1), else_=0)
    )
    rpc = func.sum(
        case((and_(Interaction.direction == "outbound", Interaction.right_party_contact.is_(True)), 1), else_=0)
    )
    outbound_vm = func.sum(
        case((and_(Interaction.direction == "outbound", Interaction.voicemail.is_(True)), 1), else_=0)
    )
    outbound_no_answer = func.sum(
        case((and_(Interaction.direction == "outbound", Interaction.abandoned.is_(True)), 1), else_=0)
    )
    handle_seconds = (
        func.coalesce(Interaction.talk_time_seconds, 0)
        + func.coalesce(Interaction.hold_time_seconds, 0)
        + func.coalesce(Interaction.wrap_time_seconds, 0)
    )
    sla_met = func.sum(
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
    sla_breached = func.sum(
        case(
            (
                and_(
                    Interaction.answered_at.isnot(None),
                    Interaction.queue_time_seconds.isnot(None),
                    Interaction.queue_time_seconds > Queue.sla_target_seconds,
                ),
                1,
            ),
            else_=0,
        )
    )
    nps_promoters = func.sum(
        case((and_(Interaction.nps_score.isnot(None), Interaction.nps_score >= 9), 1), else_=0)
    )
    nps_passives = func.sum(
        case(
            (
                and_(
                    Interaction.nps_score.isnot(None),
                    Interaction.nps_score >= 7,
                    Interaction.nps_score <= 8,
                ),
                1,
            ),
            else_=0,
        )
    )
    nps_detractors = func.sum(
        case((and_(Interaction.nps_score.isnot(None), Interaction.nps_score <= 6), 1), else_=0)
    )
    survey_responses = func.sum(case((Interaction.csat_score.isnot(None), 1), else_=0))

    return {
        "total_interactions": count_all.label("total_interactions"),
        "inbound_count": inbound.label("inbound_count"),
        "outbound_count": outbound.label("outbound_count"),
        "completed_count": completed.label("completed_count"),
        "abandoned_count": abandoned.label("abandoned_count"),
        "abandon_rate": (abandoned * 100.0 / func.nullif(count_all, 0)).label("abandon_rate"),
        "transfer_count": transferred.label("transfer_count"),
        "transfer_rate": (transferred * 100.0 / func.nullif(completed, 0)).label("transfer_rate"),
        "voicemail_count": voicemail.label("voicemail_count"),
        "repeat_contact_count": repeat.label("repeat_contact_count"),
        "repeat_contact_rate": (repeat * 100.0 / func.nullif(count_all, 0)).label("repeat_contact_rate"),
        "avg_handle_time": func.avg(handle_seconds).label("avg_handle_time"),
        "avg_talk_time": func.avg(Interaction.talk_time_seconds).label("avg_talk_time"),
        "avg_hold_time": func.avg(Interaction.hold_time_seconds).label("avg_hold_time"),
        "avg_wrap_time": func.avg(Interaction.wrap_time_seconds).label("avg_wrap_time"),
        "avg_queue_time": func.avg(Interaction.queue_time_seconds).label("avg_queue_time"),
        "avg_speed_of_answer": func.avg(Interaction.queue_time_seconds).label("avg_speed_of_answer"),
        "avg_ring_time": func.avg(Interaction.ring_time_seconds).label("avg_ring_time"),
        "longest_wait_time": func.max(Interaction.queue_time_seconds).label("longest_wait_time"),
        "calls_offered": count_all.label("calls_offered"),
        "calls_answered": answered.label("calls_answered"),
        "answer_rate": (answered * 100.0 / func.nullif(count_all, 0)).label("answer_rate"),
        "sla_met_count": sla_met.label("sla_met_count"),
        "sla_breached_count": sla_breached.label("sla_breached_count"),
        "service_level": (sla_met * 100.0 / func.nullif(answered, 0)).label("service_level"),
        "sla_compliance": (sla_met * 100.0 / func.nullif(answered, 0)).label("sla_compliance"),
        "throughput_per_hour": (completed / hours).label("throughput_per_hour"),
        "contacts_per_hour": (completed / hours).label("contacts_per_hour"),
        "escalation_rate": (escalations * 100.0 / func.nullif(completed, 0)).label("escalation_rate"),
        "fcr_rate": (fcr_yes * 100.0 / func.nullif(completed, 0)).label("fcr_rate"),
        "agent_csat_avg": func.avg(Interaction.csat_score).label("agent_csat_avg"),
        "csat_avg": func.avg(Interaction.csat_score).label("csat_avg"),
        "nps_avg": func.avg(Interaction.nps_score).label("nps_avg"),
        "nps_promoters": nps_promoters.label("nps_promoters"),
        "nps_passives": nps_passives.label("nps_passives"),
        "nps_detractors": nps_detractors.label("nps_detractors"),
        "survey_response_rate": (survey_responses * 100.0 / func.nullif(completed, 0)).label("survey_response_rate"),
        "total_dials": outbound.label("total_dials"),
        "contacts_reached": outbound_answered.label("contacts_reached"),
        "contact_rate": (outbound_answered * 100.0 / func.nullif(outbound, 0)).label("contact_rate"),
        "right_party_contacts": rpc.label("right_party_contacts"),
        "right_party_contact_rate": (rpc * 100.0 / func.nullif(outbound_answered, 0)).label("right_party_contact_rate"),
        "outbound_voicemail_rate": (outbound_vm * 100.0 / func.nullif(outbound, 0)).label("outbound_voicemail_rate"),
        "outbound_no_answer_rate": (outbound_no_answer * 100.0 / func.nullif(outbound, 0)).label("outbound_no_answer_rate"),
        "dials_per_hour": (outbound / hours).label("dials_per_hour"),
        "avg_outbound_handle_time": func.avg(handle_seconds).label("avg_outbound_handle_time"),
    }


def _sql_metric_names(metrics: List[str]) -> List[str]:
    cols = _metric_columns()
    out: List[str] = []
    for name in metrics:
        definition = METRIC_BY_ID.get(name)
        if definition and (definition.engine_only or definition.distribution):
            continue
        if name in cols:
            out.append(name)
    return out


def _bucket_expression(group_by: str, session: AsyncSession) -> Any:
    dialect = session.bind.dialect.name
    if group_by == "date":
        if dialect == "sqlite":
            return func.strftime("%Y-%m-%d", Interaction.started_at).label("date")
        return func.date_trunc("day", Interaction.started_at).label("date")
    if group_by == "week":
        if dialect == "sqlite":
            return func.strftime("%Y-W%W", Interaction.started_at).label("week")
        return func.date_trunc("week", Interaction.started_at).label("week")
    if group_by == "month":
        if dialect == "sqlite":
            return func.strftime("%Y-%m", Interaction.started_at).label("month")
        return func.date_trunc("month", Interaction.started_at).label("month")
    if group_by == "hour":
        if dialect == "sqlite":
            return func.strftime("%H", Interaction.started_at).label("hour")
        return func.extract("hour", Interaction.started_at).label("hour")
    return None


def _group_select_cols(group_by: str, session: AsyncSession) -> Tuple[List[Any], List[Any], bool]:
    """Return select columns, group-by columns, and whether Campaign join is needed."""
    needs_campaign = False
    if group_by == "agent":
        return (
            [Interaction.agent_id.label("agent_id"), func.max(Interaction.agent_name).label("agent_name")],
            [Interaction.agent_id],
            needs_campaign,
        )
    if group_by == "queue":
        return (
            [Interaction.queue_id.label("queue_id"), func.max(Interaction.queue_name).label("queue_name")],
            [Interaction.queue_id],
            needs_campaign,
        )
    if group_by == "channel":
        return ([Interaction.channel.label("channel")], [Interaction.channel], needs_campaign)
    if group_by in ("date", "hour", "week", "month"):
        bucket = _bucket_expression(group_by, session)
        return ([bucket], [bucket], needs_campaign)
    if group_by == "disposition":
        return ([Interaction.disposition_name.label("disposition_name")], [Interaction.disposition_name], needs_campaign)
    if group_by == "team":
        return (
            [
                Interaction.team_id.label("team_id"),
                func.max(Interaction.team_name).label("team_name"),
            ],
            [Interaction.team_id, Interaction.team_name],
            needs_campaign,
        )
    if group_by == "campaign":
        needs_campaign = True
        return (
            [
                Interaction.campaign_id.label("campaign_id"),
                func.max(Campaign.name).label("campaign_name"),
            ],
            [Interaction.campaign_id],
            needs_campaign,
        )
    raise ValueError(f"Unsupported group_by: {group_by}")


async def _execute_aggregate_report(
    report: SavedReport,
    tenant_id,
    session: AsyncSession,
    *,
    date_from: datetime,
    date_to: datetime,
    user=None,
) -> Optional[Dict[str, Any]]:
    config = report.config or {}
    metrics = config.get("metrics") or []
    sql_metrics = _sql_metric_names(metrics)
    if not sql_metrics:
        return None

    metric_cols = _metric_columns(hours=max((date_to - date_from).total_seconds() / 3600.0, 1e-9))
    needs_queue = _needs_queue_join(sql_metrics)
    select_cols = []
    for metric_name in sql_metrics:
        select_cols.append(metric_cols[metric_name])

    stmt = select(*select_cols)
    if needs_queue:
        stmt = stmt.select_from(Interaction).join(Queue, _queue_join())
    else:
        stmt = stmt.select_from(Interaction)
    stmt = _apply_report_filters(stmt, tenant_id, date_from, date_to, config)
    if user is not None:
        stmt = await BUAccessService().apply_bu_filter(stmt, user, Interaction, session)
        if needs_queue:
            stmt = await BUAccessService().apply_bu_filter(stmt, user, Queue, session)
    row = (await session.execute(stmt)).mappings().one()
    return dict(row)


def _append_comparison_columns(
    current: Dict[str, Any], previous: Dict[str, Any], metrics: List[str]
) -> Dict[str, Any]:
    merged = dict(current)
    for metric_name in metrics:
        if metric_name not in current:
            continue
        cur_val = current.get(metric_name)
        prev_val = previous.get(metric_name)
        merged[f"{metric_name}_previous"] = prev_val
        if cur_val is None or prev_val is None:
            merged[f"{metric_name}_change_pct"] = None
            continue
        try:
            cur_f = float(cur_val)
            prev_f = float(prev_val)
            if prev_f == 0:
                merged[f"{metric_name}_change_pct"] = None if cur_f == 0 else 100.0
            else:
                merged[f"{metric_name}_change_pct"] = round((cur_f - prev_f) / prev_f * 100.0, 2)
        except (TypeError, ValueError):
            merged[f"{metric_name}_change_pct"] = None
    return merged


async def _run_grouped_report(
    report: SavedReport,
    tenant_id,
    session: AsyncSession,
    *,
    user=None,
) -> List[Dict[str, Any]]:
    config = report.config or {}
    metrics = config.get("metrics") or []
    group_by = config.get("group_by")
    date_from, date_to = _get_date_range_from_report(report)
    bu = BUAccessService()
    metric_cols = _metric_columns(hours=max((date_to - date_from).total_seconds() / 3600.0, 1e-9))
    sql_metrics = _sql_metric_names(metrics)
    needs_queue = _needs_queue_join(sql_metrics)

    select_cols, group_cols, needs_campaign = _group_select_cols(group_by, session)
    for metric_name in sql_metrics:
        select_cols.append(metric_cols[metric_name])

    stmt = select(*select_cols).select_from(Interaction)
    if needs_campaign:
        stmt = stmt.outerjoin(
            Campaign,
            and_(Campaign.campaign_id == Interaction.campaign_id, Campaign.tenant_id == Interaction.tenant_id),
        )
    if needs_queue:
        stmt = stmt.join(Queue, _queue_join())
    stmt = _apply_report_filters(stmt, tenant_id, date_from, date_to, config).group_by(*group_cols)

    if group_by == "agent":
        stmt = stmt.where(Interaction.agent_id.isnot(None))
    elif group_by == "queue":
        stmt = stmt.where(Interaction.queue_id.isnot(None))
    elif group_by == "disposition":
        stmt = stmt.where(Interaction.disposition_name.isnot(None))
    elif group_by == "team":
        stmt = stmt.where(Interaction.team_id.isnot(None))
    elif group_by == "campaign":
        stmt = stmt.where(Interaction.campaign_id.isnot(None))

    if user is not None:
        stmt = await bu.apply_bu_filter(stmt, user, Interaction, session)
        if needs_queue:
            stmt = await bu.apply_bu_filter(stmt, user, Queue, session)

    rows = (await session.execute(stmt)).mappings().all()
    return [dict(row) for row in rows]


async def run_report(report: SavedReport, tenant_id, session: AsyncSession, *, user=None) -> List[Dict[str, Any]]:
    config = report.config or {}
    metrics = config.get("metrics") or []
    group_by = config.get("group_by")
    date_from, date_to = _get_date_range_from_report(report)

    if group_by in GROUPED_DIMENSIONS:
        return await _run_grouped_report(report, tenant_id, session, user=user)

    filters = _metric_filters_from_config(date_from, date_to, config)
    engine = MetricsEngine(session)
    sql_metrics = _sql_metric_names(metrics)
    engine_metrics = [m for m in metrics if m not in sql_metrics]

    if group_by is None and metrics:
        summary_row: Dict[str, Any] = {}
        if sql_metrics:
            aggregate_row = await _execute_aggregate_report(
                report, tenant_id, session, date_from=date_from, date_to=date_to, user=user
            )
            if aggregate_row:
                summary_row.update(aggregate_row)

        if config.get("compare_previous") and sql_metrics:
            prev_from, prev_to = _previous_date_range(date_from, date_to)
            prev_row = await _execute_aggregate_report(
                report, tenant_id, session, date_from=prev_from, date_to=prev_to, user=user
            )
            if prev_row:
                summary_row = _append_comparison_columns(summary_row, prev_row, sql_metrics)

        for metric_name in engine_metrics:
            value = await engine.compute(metric_name, tenant_id, filters, user=user)
            summary_row[metric_name] = value

        if summary_row:
            if engine_metrics and not sql_metrics:
                return [{"metric": k, "value": v} for k, v in summary_row.items()]
            return [summary_row]

    out: List[Dict[str, Any]] = []
    for metric_name in metrics:
        value = await engine.compute(metric_name, tenant_id, filters, user=user)
        out.append({"metric": metric_name, "value": value})
    return out


async def export_report(
    report: SavedReport,
    tenant_id,
    session: AsyncSession,
    format: str,
    *,
    user=None,
) -> Tuple[Iterable[bytes], str, Dict[str, str]]:
    data = await run_report(report, tenant_id, session, user=user)
    tenant_name = None
    try:
        tenant_row = await session.execute(select(Tenant).where(Tenant.tenant_id == tenant_id))
        tenant = tenant_row.scalar_one_or_none()
        tenant_name = tenant.name if tenant else None
    except Exception:
        tenant_name = None

    date_from, date_to = _get_date_range_from_report(report)
    chart_config = build_chart_config(report, data, date_from, date_to)
    if format == "csv":
        return _export_csv_stream(data)
    if format == "xlsx":
        return _export_xlsx_bytes(data, filename_base=report.name or "report")
    if format == "pdf":
        return _export_pdf_bytes(
            data,
            filename_base=report.name or "report",
            tenant_name=tenant_name,
            date_from=date_from,
            date_to=date_to,
            chart_config=chart_config,
        )
    raise ValueError(f"Unsupported export format: {format}")


def _export_csv_stream(rows: List[Dict[str, Any]]) -> Tuple[Iterable[bytes], str, Dict[str, str]]:
    fieldnames = list(rows[0].keys()) if rows else ["metric", "value"]

    def gen() -> Iterable[bytes]:
        buf = io.StringIO()
        writer = csv.DictWriter(buf, fieldnames=fieldnames)
        writer.writeheader()
        yield buf.getvalue().encode("utf-8")
        buf.seek(0)
        buf.truncate(0)
        for r in rows:
            writer = csv.DictWriter(buf, fieldnames=fieldnames)
            writer.writerow({k: r.get(k) for k in fieldnames})
            yield buf.getvalue().encode("utf-8")
            buf.seek(0)
            buf.truncate(0)

    return gen(), "text/csv", {}


def _export_xlsx_bytes(rows: List[Dict[str, Any]], filename_base: str) -> Tuple[Iterable[bytes], str, Dict[str, str]]:
    from openpyxl import Workbook

    wb = Workbook()
    ws = wb.active
    ws.title = "Report"
    if not rows:
        ws.append(["No data"])
    else:
        headers = list(rows[0].keys())
        ws.append(headers)
        for r in rows:
            ws.append([r.get(h) for h in headers])

    bio = io.BytesIO()
    wb.save(bio)
    return [bio.getvalue()], "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", {}


def _export_pdf_bytes(
    rows: List[Dict[str, Any]],
    filename_base: str,
    tenant_name: Optional[str],
    date_from: datetime,
    date_to: datetime,
    chart_config: Optional[Dict[str, Any]] = None,
) -> Tuple[Iterable[bytes], str, Dict[str, str]]:
    from weasyprint import HTML

    chart_b64 = _matplotlib_chart_png(chart_config)
    chart_html = ""
    if chart_b64:
        chart_html = (
            f"<img src='data:image/png;base64,{chart_b64}' "
            f"style='max-width:100%; height: auto; margin-bottom: 18px;'/>"
        )

    if rows and not ("metric" in rows[0] and "value" in rows[0]):
        headers = list(rows[0].keys())
        table_rows = "".join(
            "<tr>" + "".join(f"<td>{json.dumps(r.get(h), ensure_ascii=False)}</td>" for h in headers) + "</tr>"
            for r in rows[:50]
        )
        table_head = "".join(f"<th>{h}</th>" for h in headers)
    else:
        table_head = "<th>Metric</th><th>Value</th>"
        table_rows = "".join(
            f"<tr><td>{r.get('metric')}</td><td>{json.dumps(r.get('value'), ensure_ascii=False)}</td></tr>"
            for r in rows
        )

    subtitle = chart_config.get("subtitle") if chart_config else _format_date_range_subtitle(date_from, date_to)

    html = f"""
    <html>
      <head><meta charset="utf-8"></head>
      <body style="font-family: Arial, sans-serif; padding: 24px;">
        <h2 style="margin: 0 0 12px 0;">{filename_base}</h2>
        <p style="color: #555; margin: 0 0 6px 0;">
          Tenant: {tenant_name or "Unknown"}<br/>
          Period: {subtitle}
        </p>
        <p style="color: #555; margin: 0 0 18px 0;">Generated at {datetime.utcnow().isoformat()}Z</p>
        {chart_html}
        <table style="border-collapse: collapse; width: 100%;">
          <thead><tr>{table_head}</tr></thead>
          <tbody>{table_rows}</tbody>
        </table>
      </body>
    </html>
    """
    pdf_bytes = HTML(string=html).write_pdf()
    return [pdf_bytes], "application/pdf", {}


_REPORT_TEMPLATES: Optional[List[Dict[str, Any]]] = None


def list_report_templates() -> List[Dict[str, Any]]:
    global _REPORT_TEMPLATES
    if _REPORT_TEMPLATES is None:
        templates_path = Path(__file__).resolve().parent.parent / "data" / "report_templates.json"
        with templates_path.open(encoding="utf-8") as handle:
            _REPORT_TEMPLATES = json.load(handle)
    return _REPORT_TEMPLATES
