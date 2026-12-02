from __future__ import annotations

import base64
import csv
import html as html_lib
import io
import json
import uuid
from datetime import date, datetime
from pathlib import Path
from decimal import Decimal
from typing import Any, Dict, Iterable, List, Optional, Tuple
from urllib.parse import quote

import matplotlib

matplotlib.use("Agg")
import matplotlib.dates as mdates
import matplotlib.pyplot as plt

from sqlalchemy import and_, case, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Agent, Campaign, Interaction, Queue, SavedReport, Tenant
from app.metrics.catalog import METRIC_BY_ID, get_metric_label, get_metric_unit
from app.metrics.definitions import (
    OUTCOME_COUNT_METRICS,
    OUTCOME_RATE_METRICS,
    abandon_rate_expr,
    abandon_sums,
    dial_condition,
    dial_outcome_condition,
    elapsed_hours,
    escalated_condition,
    live_contact_condition,
    short_abandon_threshold,
)
from app.metrics.service_level import DEFAULT_SL_METHOD, SL_METHODS, resolve_method, sl_conditions, sl_percent_expr, sl_sums
from app.services.metrics_engine import MetricFilters, MetricsEngine
from app.services.tenant_time import LocalTime, tenant_zone_name
from app.services.bu_access_service import BUAccessService

NAVY = "#1A3A6B"
DISTRIBUTION_METRICS = frozenset(
    m.id for m in METRIC_BY_ID.values() if m.distribution
)
TIME_DIMENSIONS = frozenset({"date", "hour", "week", "month"})
DIMENSION_COLUMNS = frozenset(
    {
        "agent_id",
        "agent_name",
        "queue_id",
        "queue_name",
        "campaign_id",
        "campaign_name",
        "channel",
        "team_id",
        "team_name",
        "disposition_name",
        "date",
        "week",
        "month",
        "hour",
        "bucket",
        "series",
        "day",
        "metric",
    }
)
DIMENSION_LABELS = {
    "agent_id": "Agent ID",
    "agent_name": "Agent",
    "queue_id": "Queue ID",
    "queue_name": "Queue",
    "campaign_id": "Campaign ID",
    "campaign_name": "Campaign",
    "channel": "Channel",
    "team_id": "Team ID",
    "team_name": "Team",
    "disposition_name": "Disposition",
    "date": "Date",
    "week": "Week",
    "month": "Month",
    "hour": "Hour",
    "bucket": "Bucket",
    "series": "Series",
    "day": "Day",
    "metric": "Metric",
}
METRIC_UNIT_SUFFIX = {
    "count": "count",
    "percent": "%",
    "seconds": "seconds",
    "score": "score",
}


def _metric_header_label(metric_id: str) -> str:
    label = get_metric_label(metric_id)
    unit = get_metric_unit(metric_id)
    suffix = METRIC_UNIT_SUFFIX.get(unit)
    if not suffix or unit in {"trend", "distribution", "heatmap", "list"}:
        return label
    return f"{label} ({suffix})"


def _resolve_metric_id_for_column(column_key: str, report_metrics: List[str]) -> Optional[str]:
    if column_key in METRIC_BY_ID:
        return column_key
    if column_key.endswith("_previous"):
        base = column_key[: -len("_previous")]
        return base if base in METRIC_BY_ID else None
    if column_key.endswith("_change_pct"):
        base = column_key[: -len("_change_pct")]
        return base if base in METRIC_BY_ID else None
    for metric_id in report_metrics:
        if get_metric_label(metric_id) == column_key:
            return metric_id
    return None


def _report_column_header(column_key: str, report_metrics: List[str]) -> str:
    if column_key in DIMENSION_COLUMNS:
        return DIMENSION_LABELS.get(column_key, column_key.replace("_", " ").title())

    if column_key.endswith("_previous"):
        metric_id = _resolve_metric_id_for_column(column_key, report_metrics)
        if metric_id:
            return f"{_metric_header_label(metric_id)} (Previous)"
        return column_key.replace("_", " ").title()

    if column_key.endswith("_change_pct"):
        metric_id = _resolve_metric_id_for_column(column_key, report_metrics)
        if metric_id:
            return f"{get_metric_label(metric_id)} Change (%)"
        return column_key.replace("_", " ").title()

    metric_id = _resolve_metric_id_for_column(column_key, report_metrics)
    if metric_id:
        return _metric_header_label(metric_id)

    if column_key == "value" and len(report_metrics) == 1:
        return _metric_header_label(report_metrics[0])

    return column_key.replace("_", " ").title()


def _format_report_number(value: Any) -> Any:
    if value is None or isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return round(float(value), 2)
    if isinstance(value, Decimal):
        return round(float(value), 2)
    if isinstance(value, str):
        try:
            parsed = float(value)
        except ValueError:
            return value
        return round(parsed, 2)
    return value


def _format_report_row(row: Dict[str, Any]) -> Dict[str, Any]:
    return {key: _format_report_number(value) for key, value in row.items()}


def _format_report_rows(rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    return [_format_report_row(row) for row in rows]


def _format_chart_config(chart_config: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    if not chart_config:
        return chart_config
    formatted = dict(chart_config)
    data = formatted.get("data") or []
    formatted["data"] = [
        {
            **point,
            "value": _format_report_number(point.get("value")),
        }
        if isinstance(point, dict)
        else point
        for point in data
    ]
    return formatted


def _finalize_report_output(
    report: SavedReport,
    rows: List[Dict[str, Any]],
    chart_config: Optional[Dict[str, Any]],
) -> Tuple[List[Dict[str, Any]], Optional[Dict[str, Any]]]:
    return _format_report_rows(rows), _format_chart_config(chart_config)
CATEGORICAL_DIMENSIONS = frozenset({"agent", "queue", "channel", "team", "disposition", "campaign"})
GROUPED_DIMENSIONS = TIME_DIMENSIONS | CATEGORICAL_DIMENSIONS

DONUT_COLORS = ["#1A3A6B", "#2563eb", "#3b82f6", "#60a5fa", "#93c5fd", "#cbd5e1"]

TREND_METRICS = frozenset(
    {
        "volume_trend",
        "aht_trend",
        "abandon_rate_trend",
        "sla_trend",
        "csat_trend",
        "fcr_trend",
        "repeat_contact_rate_trend",
    }
)
HEATMAP_METRICS = frozenset({"volume_heatmap", "aht_heatmap", "abandon_heatmap"})
INTERVAL_METRICS = TREND_METRICS | HEATMAP_METRICS
VALID_TREND_INTERVALS = frozenset({"30min", "hour", "day", "week"})
DAY_OF_WEEK_LABELS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
INTERVAL_LABELS = {
    "30min": "30 minutes",
    "hour": "Hour",
    "day": "Day",
    "week": "Week",
}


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
    trend_interval = config.get("trend_interval")
    if trend_interval not in VALID_TREND_INTERVALS:
        trend_interval = None
    return MetricFilters(
        date_from=date_from,
        date_to=date_to,
        agent_ids=raw.get("agent_ids") or None,
        queue_ids=raw.get("queue_ids") or None,
        channels=raw.get("channels") or None,
        connector_ids=raw.get("connector_ids") or None,
        campaign_ids=raw.get("campaign_ids") or None,
        trend_interval=trend_interval,
        service_level_method=config.get("service_level_method") or None,
    )


SL_METRIC_IDS = {"service_level", "sla_compliance", "sla_trend"}


async def _tenant_short_abandon_default(session: AsyncSession, tenant_id) -> int:
    tenant = await session.get(Tenant, tenant_id)
    return int(((tenant.settings or {}) if tenant else {}).get("short_abandon_seconds") or 10)


async def report_service_level_method(session: AsyncSession, tenant_id, config: Dict[str, Any]) -> str:
    """The report's Service Level calculation, or the tenant default."""
    tenant = await session.get(Tenant, tenant_id)
    return resolve_method((config or {}).get("service_level_method"), (tenant.settings if tenant else None) or {})


# Abandon columns use each queue's short-abandon threshold (outer join, so no row is dropped).
ABANDON_METRIC_IDS = {"abandon_rate", "abandoned_count", "true_abandon_rate", "true_abandoned_count", "short_abandoned_count"}


def _needs_queue_join(metric_names: List[str]) -> bool:
    return any(
        (METRIC_BY_ID.get(name) and METRIC_BY_ID[name].requires_queue_join) or name in ABANDON_METRIC_IDS
        for name in metric_names
    )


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
            # Already the instant the tenant-local bucket starts; do not truncate in UTC.
            return raw.isoformat()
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


def _is_trend_payload(value: Any) -> bool:
    return isinstance(value, dict) and isinstance(value.get("buckets"), list)


def _is_heatmap_payload(value: Any) -> bool:
    return (
        isinstance(value, dict)
        and isinstance(value.get("values"), list)
        and isinstance(value.get("hour_of_day"), list)
        and isinstance(value.get("day_of_week"), list)
    )


def _collect_metric_values(metrics: List[str], data: List[Dict[str, Any]]) -> Dict[str, Any]:
    values: Dict[str, Any] = {}
    if not data:
        return values
    if all("metric" in row and "value" in row for row in data):
        for row in data:
            metric_id = row.get("metric")
            if isinstance(metric_id, str):
                values[metric_id] = row.get("value")
        return values
    if len(data) == 1:
        row = data[0]
        for metric_id in metrics:
            if metric_id in row:
                values[metric_id] = row[metric_id]
    return values


def _normalize_bucket_timestamp(raw_key: Any, date_from: datetime) -> str:
    if raw_key is None:
        return date_from.isoformat()
    if isinstance(raw_key, datetime):
        return raw_key.isoformat()
    text = str(raw_key)
    if "T" in text or "-" in text and len(text) >= 10:
        return text if "T" in text else f"{text}T00:00:00"
    try:
        hour = int(float(text))
        return date_from.replace(hour=hour, minute=0, second=0, microsecond=0).isoformat()
    except (TypeError, ValueError):
        return text


def flatten_interval_report_data(metrics: List[str], data: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    metric_values = _collect_metric_values(metrics, data)
    trend_metrics = [m for m in metrics if _is_trend_payload(metric_values.get(m))]
    heatmap_metrics = [m for m in metrics if _is_heatmap_payload(metric_values.get(m))]

    if not trend_metrics and not heatmap_metrics:
        return data

    rows: List[Dict[str, Any]] = []

    if trend_metrics:
        merged: Dict[Tuple[str, str], Dict[str, Any]] = {}
        for metric_id in trend_metrics:
            payload = metric_values[metric_id]
            label = _metric_label(metric_id)
            for bucket in payload.get("buckets") or []:
                if not isinstance(bucket, dict):
                    continue
                bucket_key = str(bucket.get("key", ""))
                series = str(bucket.get("series") or "")
                merge_key = (bucket_key, series)
                row = merged.setdefault(
                    merge_key,
                    {"bucket": bucket_key, **({"series": series} if series else {})},
                )
                row[label] = bucket.get("value")
        rows.extend(sorted(merged.values(), key=lambda item: (item.get("bucket", ""), item.get("series", ""))))

    for metric_id in heatmap_metrics:
        payload = metric_values[metric_id]
        matrix = payload.get("values") or []
        metric_label = _metric_label(metric_id)
        for dow_index, row_values in enumerate(matrix):
            if not isinstance(row_values, list):
                continue
            day_label = DAY_OF_WEEK_LABELS[dow_index] if dow_index < len(DAY_OF_WEEK_LABELS) else str(dow_index)
            for hour_index, value in enumerate(row_values):
                rows.append(
                    {
                        "metric": metric_label,
                        "day": day_label,
                        "hour": hour_index,
                        "value": value,
                    }
                )

    return rows if rows else data


def _build_trend_line_chart(
    metrics: List[str],
    data: List[Dict[str, Any]],
    date_from: datetime,
    date_to: datetime,
    *,
    trend_interval: Optional[str],
) -> Optional[Dict[str, Any]]:
    metric_values = _collect_metric_values(metrics, data)
    trend_metrics = [m for m in metrics if m in TREND_METRICS and _is_trend_payload(metric_values.get(m))]
    if not trend_metrics:
        return None

    line_data: List[Dict[str, Any]] = []
    for metric_id in trend_metrics:
        payload = metric_values[metric_id]
        metric_label = _metric_label(metric_id)
        for bucket in payload.get("buckets") or []:
            if not isinstance(bucket, dict):
                continue
            series_name = str(bucket.get("series") or metric_label)
            if bucket.get("series") and len(trend_metrics) > 1:
                series_name = f"{metric_label} · {bucket['series']}"
            elif len(trend_metrics) > 1:
                series_name = metric_label
            line_data.append(
                {
                    "timestamp": _normalize_bucket_timestamp(bucket.get("key"), date_from),
                    "value": float(bucket.get("value") or 0.0),
                    "series": series_name,
                }
            )

    if not line_data:
        return None

    interval_key = trend_interval if trend_interval in VALID_TREND_INTERVALS else "hour"
    subtitle = _format_date_range_subtitle(date_from, date_to)
    if interval_key in INTERVAL_LABELS:
        subtitle = f"{subtitle} · {INTERVAL_LABELS[interval_key]} buckets"

    series_count = len({point["series"] for point in line_data})
    title = _metric_header_label(trend_metrics[0]) if len(trend_metrics) == 1 else "Interval trends"
    return {
        "chart_type": "line",
        "title": title,
        "subtitle": subtitle,
        "x_label": INTERVAL_LABELS.get(interval_key, "Time"),
        "y_label": _metric_header_label(trend_metrics[0]) if len(trend_metrics) == 1 else "Value",
        "data": line_data,
        "series_count": max(series_count, 1),
    }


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
            "title": _metric_header_label(distribution_metric),
            "subtitle": subtitle,
            "x_label": "",
            "y_label": "Count",
            "data": donut_data,
            "series_count": 1,
        }

    trend_chart = _build_trend_line_chart(
        metrics,
        data,
        date_from,
        date_to,
        trend_interval=config.get("trend_interval"),
    )
    if trend_chart:
        return trend_chart

    if group_by is None and len(metrics) == 1:
        return {
            "chart_type": "none",
            "title": _metric_header_label(metrics[0]),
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
        title = _metric_header_label(metric_names[0]) if len(metric_names) == 1 else "Trend by " + group_by.title()
        return {
            "chart_type": "line",
            "title": title,
            "subtitle": subtitle,
            "x_label": {"date": "Date", "hour": "Hour", "week": "Week", "month": "Month"}.get(group_by, group_by.title()),
            "y_label": _metric_header_label(metric_names[0]) if len(metric_names) == 1 else "Value",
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
        title = _metric_header_label(metric_names[0]) if len(metric_names) == 1 else "Breakdown by " + group_by.title()
        return {
            "chart_type": "bar",
            "title": title,
            "subtitle": subtitle,
            "x_label": group_by.replace("_", " ").title(),
            "y_label": _metric_header_label(metric_names[0]) if len(metric_names) == 1 else "Value",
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
    metrics = (report.config or {}).get("metrics") or []
    display_data = flatten_interval_report_data(metrics, data)
    return _finalize_report_output(report, display_data, chart_config)


def _metric_columns(
    *, hours: float = 1.0, sl_method: str = DEFAULT_SL_METHOD, short_abandon_default: int = 10
) -> Dict[str, Any]:
    """SQL aggregate expressions aligned with MetricsEngine definitions."""
    count_all = func.count()
    answered = func.sum(case((Interaction.answered_at.isnot(None), 1), else_=0))
    # Inbound abandons; outbound unanswered calls are No Answer, not abandons.
    abandoned = func.sum(case((and_(Interaction.direction == "inbound", Interaction.abandoned.is_(True)), 1), else_=0))
    ab = abandon_sums(short_abandon_threshold(short_abandon_default))
    transferred = func.sum(case((Interaction.transferred.is_(True), 1), else_=0))
    voicemail = func.sum(case((Interaction.voicemail.is_(True), 1), else_=0))
    repeat = func.sum(case((Interaction.repeat_contact.is_(True), 1), else_=0))
    completed = func.sum(
        case((and_(Interaction.abandoned.is_(False), Interaction.ended_at.isnot(None)), 1), else_=0)
    )
    inbound = func.sum(case((Interaction.direction == "inbound", 1), else_=0))
    outbound = func.sum(case((Interaction.direction == "outbound", 1), else_=0))
    fcr_yes = func.sum(case((Interaction.fcr.is_(True), 1), else_=0))
    escalations = func.sum(case((escalated_condition(), 1), else_=0))
    # Contacts reached: answered by a live person; voicemail is not a contact.
    outbound_answered = func.sum(case((live_contact_condition(), 1), else_=0))
    # Dials: outbound calls that were placed (never-dialled calls are not dials or attempts).
    dials = func.sum(case((dial_condition(), 1), else_=0))
    rpc = func.sum(case((and_(dial_condition(), Interaction.right_party_contact.is_(True)), 1), else_=0))
    outbound_vm = func.sum(case((and_(dial_condition(), Interaction.voicemail.is_(True)), 1), else_=0))
    outcome_counts = {
        outcome: func.sum(case((dial_outcome_condition(outcome), 1), else_=0))
        for outcome in {*OUTCOME_COUNT_METRICS.values(), *OUTCOME_RATE_METRICS.values()}
    }
    handle_seconds = (
        func.coalesce(Interaction.talk_time_seconds, 0)
        + func.coalesce(Interaction.hold_time_seconds, 0)
        + func.coalesce(Interaction.wrap_time_seconds, 0)
    )
    sl = sl_sums(Queue.sla_target_seconds, Queue.short_abandon_seconds)
    sla_met = sl["met"]
    sla_breached = func.sum(
        case(
            (and_(sl_conditions(Queue.sla_target_seconds, Queue.short_abandon_seconds)["answered"],
                  Interaction.queue_time_seconds > Queue.sla_target_seconds), 1),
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
    nps_responses = func.sum(case((Interaction.nps_score.isnot(None), 1), else_=0))
    unanswered = func.sum(
        case(
            (and_(Interaction.direction == "inbound", Interaction.answered_at.is_(None)), 1),
            else_=0,
        )
    )
    unique_agents = func.count(func.distinct(Interaction.agent_id))
    voice = func.sum(case((Interaction.channel == "voice", 1), else_=0))
    chat = func.sum(case((Interaction.channel == "chat", 1), else_=0))
    email = func.sum(case((Interaction.channel == "email", 1), else_=0))
    sms = func.sum(case((Interaction.channel == "sms", 1), else_=0))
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
    completed_talk = case(
        (
            and_(Interaction.abandoned.is_(False), Interaction.talk_time_seconds > 0),
            Interaction.talk_time_seconds,
        ),
        else_=None,
    )
    queue_time_completed = case(
        (
            and_(Interaction.abandoned.is_(False), Interaction.queue_time_seconds.isnot(None)),
            Interaction.queue_time_seconds,
        ),
        else_=None,
    )
    speed_of_answer = case(
        (
            and_(Interaction.answered_at.isnot(None), Interaction.queue_time_seconds.isnot(None)),
            Interaction.queue_time_seconds,
        ),
        else_=None,
    )
    outbound_completed_handle = case(
        (
            and_(
                Interaction.direction == "outbound",
                Interaction.abandoned.is_(False),
                Interaction.ended_at.isnot(None),
                handle_seconds > 0,
            ),
            handle_seconds,
        ),
        else_=None,
    )

    return {
        "total_interactions": count_all.label("total_interactions"),
        "inbound_count": inbound.label("inbound_count"),
        "outbound_count": outbound.label("outbound_count"),
        "completed_count": completed.label("completed_count"),
        "abandoned_count": abandoned.label("abandoned_count"),
        "abandon_rate": abandon_rate_expr(ab).label("abandon_rate"),
        "transfer_count": transferred.label("transfer_count"),
        "transfer_rate": (transferred * 100.0 / func.nullif(completed, 0)).label("transfer_rate"),
        "voicemail_count": voicemail.label("voicemail_count"),
        "voicemail_rate": (voicemail * 100.0 / func.nullif(count_all, 0)).label("voicemail_rate"),
        "unanswered_count": unanswered.label("unanswered_count"),
        "repeat_contact_count": repeat.label("repeat_contact_count"),
        "repeat_contact_rate": (repeat * 100.0 / func.nullif(count_all, 0)).label("repeat_contact_rate"),
        "avg_handle_time": func.avg(completed_handle).label("avg_handle_time"),
        "avg_talk_time": func.avg(completed_talk).label("avg_talk_time"),
        "avg_hold_time": func.avg(
            case((Interaction.hold_time_seconds > 0, Interaction.hold_time_seconds), else_=None)
        ).label("avg_hold_time"),
        "avg_wrap_time": func.avg(
            case((Interaction.wrap_time_seconds > 0, Interaction.wrap_time_seconds), else_=None)
        ).label("avg_wrap_time"),
        "avg_queue_time": func.avg(queue_time_completed).label("avg_queue_time"),
        "avg_speed_of_answer": func.avg(speed_of_answer).label("avg_speed_of_answer"),
        "avg_ring_time": func.avg(Interaction.ring_time_seconds).label("avg_ring_time"),
        "longest_wait_time": func.max(Interaction.queue_time_seconds).label("longest_wait_time"),
        "calls_offered": inbound.label("calls_offered"),
        "calls_answered": answered.label("calls_answered"),
        "answer_rate": (answered * 100.0 / func.nullif(count_all, 0)).label("answer_rate"),
        "sla_met_count": sla_met.label("sla_met_count"),
        "sla_breached_count": sla_breached.label("sla_breached_count"),
        "service_level": sl_percent_expr(sl_method, sl).label("service_level"),
        "sla_compliance": sl_percent_expr(sl_method, sl).label("sla_compliance"),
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
        "csat_response_count": survey_responses.label("csat_response_count"),
        "nps_response_count": nps_responses.label("nps_response_count"),
        "unique_agent_count": unique_agents.label("unique_agent_count"),
        "avg_interactions_per_agent": (count_all / func.nullif(unique_agents, 0)).label("avg_interactions_per_agent"),
        "voice_count": voice.label("voice_count"),
        "chat_count": chat.label("chat_count"),
        "email_count": email.label("email_count"),
        "sms_count": sms.label("sms_count"),
        "total_dials": dials.label("total_dials"),
        "contacts_reached": outbound_answered.label("contacts_reached"),
        "contact_rate": (outbound_answered * 100.0 / func.nullif(dials, 0)).label("contact_rate"),
        "right_party_contacts": rpc.label("right_party_contacts"),
        "right_party_contact_rate": (rpc * 100.0 / func.nullif(outbound_answered, 0)).label("right_party_contact_rate"),
        "outbound_voicemail_rate": (outbound_vm * 100.0 / func.nullif(dials, 0)).label("outbound_voicemail_rate"),
        "dials_per_hour": (dials / hours).label("dials_per_hour"),
        "avg_outbound_handle_time": func.avg(outbound_completed_handle).label("avg_outbound_handle_time"),
        **{
            name: outcome_counts[outcome].label(name)
            for name, outcome in OUTCOME_COUNT_METRICS.items()
        },
        **{
            name: (outcome_counts[outcome] * 100.0 / func.nullif(dials, 0)).label(name)
            for name, outcome in OUTCOME_RATE_METRICS.items()
        },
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


def _agent_join() -> Any:
    return and_(
        Agent.tenant_id == Interaction.tenant_id,
        Agent.connector_id == Interaction.connector_id,
        Agent.external_id == Interaction.agent_id,
    )


def _team_id_expression() -> Any:
    return func.coalesce(Interaction.team_id, Agent.team_id)


def _team_name_expression() -> Any:
    return func.coalesce(Interaction.team_name, Agent.team_name)


def _bucket_expression(group_by: str, session: AsyncSession, local: Optional["LocalTime"] = None) -> Any:
    """Tenant-local date/week/month bucket start, or local hour of day."""
    local = local or LocalTime(session.bind.dialect.name, "UTC")
    if group_by in ("date", "week", "month"):
        unit = "day" if group_by == "date" else group_by
        return local.bucket(Interaction.started_at, unit).label(group_by)
    if group_by == "hour":
        return local.hour_of_day(Interaction.started_at).label("hour")
    return None


def _group_select_cols(
    group_by: str, session: AsyncSession, local: Optional["LocalTime"] = None
) -> Tuple[List[Any], List[Any], bool]:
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
        bucket = _bucket_expression(group_by, session, local)
        return ([bucket], [bucket], needs_campaign)
    if group_by == "disposition":
        return ([Interaction.disposition_name.label("disposition_name")], [Interaction.disposition_name], needs_campaign)
    if group_by == "team":
        team_id_expr = _team_id_expression()
        return (
            [
                team_id_expr.label("team_id"),
                func.max(_team_name_expression()).label("team_name"),
            ],
            [team_id_expr],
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

    metric_cols = _metric_columns(
        hours=max(elapsed_hours(date_from, date_to), 1e-9),
        sl_method=await report_service_level_method(session, tenant_id, config),
        short_abandon_default=await _tenant_short_abandon_default(session, tenant_id),
    )
    needs_queue = _needs_queue_join(sql_metrics)
    select_cols = []
    for metric_name in sql_metrics:
        select_cols.append(metric_cols[metric_name])

    stmt = select(*select_cols)
    if needs_queue:
        # Outer join: SLA columns need the queue target, but rows without a synced
        # queue must still count towards every other column in the report.
        stmt = stmt.select_from(Interaction).outerjoin(Queue, _queue_join())
    else:
        stmt = stmt.select_from(Interaction)
    stmt = _apply_report_filters(stmt, tenant_id, date_from, date_to, config)
    if user is not None:
        stmt = await BUAccessService().apply_bu_filter(stmt, user, Interaction, session)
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
                # A change from zero has no defined percentage; showing +100% would be wrong.
                merged[f"{metric_name}_change_pct"] = None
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
    metric_cols = _metric_columns(
        hours=max(elapsed_hours(date_from, date_to), 1e-9),
        sl_method=await report_service_level_method(session, tenant_id, config),
        short_abandon_default=await _tenant_short_abandon_default(session, tenant_id),
    )
    sql_metrics = _sql_metric_names(metrics)
    needs_queue = _needs_queue_join(sql_metrics)

    local = LocalTime(session.bind.dialect.name, await tenant_zone_name(session, tenant_id), date_from)
    select_cols, group_cols, needs_campaign = _group_select_cols(group_by, session, local)
    for metric_name in sql_metrics:
        select_cols.append(metric_cols[metric_name])

    stmt = select(*select_cols).select_from(Interaction)
    if group_by == "team":
        stmt = stmt.outerjoin(Agent, _agent_join())
    if needs_campaign:
        stmt = stmt.outerjoin(
            Campaign,
            and_(Campaign.campaign_id == Interaction.campaign_id, Campaign.tenant_id == Interaction.tenant_id),
        )
    if needs_queue:
        stmt = stmt.outerjoin(Queue, _queue_join())
    stmt = _apply_report_filters(stmt, tenant_id, date_from, date_to, config).group_by(*group_cols)

    if group_by == "agent":
        stmt = stmt.where(Interaction.agent_id.isnot(None))
    elif group_by == "queue":
        stmt = stmt.where(Interaction.queue_id.isnot(None))
    elif group_by == "disposition":
        stmt = stmt.where(Interaction.disposition_name.isnot(None))
    elif group_by == "team":
        stmt = stmt.where(_team_id_expression().isnot(None))
    elif group_by == "campaign":
        stmt = stmt.where(Interaction.campaign_id.isnot(None))

    if user is not None:
        stmt = await bu.apply_bu_filter(stmt, user, Interaction, session)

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
    metrics = (report.config or {}).get("metrics") or []
    data = flatten_interval_report_data(metrics, data)
    tenant_name = None
    try:
        tenant_row = await session.execute(select(Tenant).where(Tenant.tenant_id == tenant_id))
        tenant = tenant_row.scalar_one_or_none()
        tenant_name = tenant.name if tenant else None
    except Exception:
        tenant_name = None

    date_from, date_to = _get_date_range_from_report(report)
    chart_config = build_chart_config(report, data, date_from, date_to)
    data, chart_config = _finalize_report_output(report, data, chart_config)
    if format == "csv":
        return _export_csv_stream(data, report_metrics=metrics)
    if format == "xlsx":
        return _export_xlsx_bytes(
            data,
            filename_base=report.name or "report",
            report_metrics=metrics,
            tz_name=await tenant_zone_name(session, tenant_id),
            sl_label=(
                SL_METHODS[await report_service_level_method(session, tenant_id, report.config or {})]["label"]
                if set(metrics) & SL_METRIC_IDS
                else None
            ),
        )
    if format == "pdf":
        return _export_pdf_bytes(
            data,
            filename_base=report.name or "report",
            tenant_name=tenant_name,
            date_from=date_from,
            date_to=date_to,
            chart_config=chart_config,
            report_metrics=metrics,
        )
    raise ValueError(f"Unsupported export format: {format}")


def _export_csv_stream(
    rows: List[Dict[str, Any]], *, report_metrics: Optional[List[str]] = None
) -> Tuple[Iterable[bytes], str, Dict[str, str]]:
    metrics = report_metrics or []
    raw_fieldnames = list(rows[0].keys()) if rows else ["metric", "value"]
    fieldnames = [_report_column_header(name, metrics) for name in raw_fieldnames]

    def gen() -> Iterable[bytes]:
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(fieldnames)
        yield buf.getvalue().encode("utf-8")
        buf.seek(0)
        buf.truncate(0)
        for row in rows:
            writer.writerow([row.get(key) for key in raw_fieldnames])
            yield buf.getvalue().encode("utf-8")
            buf.seek(0)
            buf.truncate(0)

    return gen(), "text/csv", {}


def _xlsx_cell(value: Any, tz: Any = None) -> Any:
    """Excel has no time zone support: convert to the tenant's local time, then drop
    the offset. An "Info" sheet names the zone so the times are labelled."""
    if isinstance(value, datetime) and value.tzinfo is not None:
        if tz is not None:
            value = value.astimezone(tz)
        return value.replace(tzinfo=None)
    if isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=False, default=str)
    return value


def _export_xlsx_bytes(
    rows: List[Dict[str, Any]],
    filename_base: str,
    *,
    report_metrics: Optional[List[str]] = None,
    tz_name: str = "UTC",
    sl_label: Optional[str] = None,
) -> Tuple[Iterable[bytes], str, Dict[str, str]]:
    from openpyxl import Workbook

    from app.services.tenant_time import zone

    metrics = report_metrics or []
    tz = zone(tz_name)
    wb = Workbook()
    ws = wb.active
    ws.title = "Report"
    info = wb.create_sheet("Info")
    info.append(["Times shown in", tz_name])
    if sl_label:
        info.append(["Service Level calculation", sl_label])
    if not rows:
        ws.append(["No data"])
    else:
        raw_headers = list(rows[0].keys())
        headers = [_report_column_header(name, metrics) for name in raw_headers]
        ws.append(headers)
        for row in rows:
            ws.append([_xlsx_cell(row.get(header), tz) for header in raw_headers])

    bio = io.BytesIO()
    wb.save(bio)
    return [bio.getvalue()], "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", {}


def content_disposition_attachment(filename: str) -> str:
    """RFC 6266 attachment header: quoted ASCII fallback plus UTF-8 filename*.

    Report names are user input; unquoted they break on ';' and non-latin-1 characters
    cannot be encoded in a header at all.
    """
    fallback = "".join(
        ch if 32 <= ord(ch) < 127 and ch not in '"\\' else "_" for ch in filename
    )
    return f"attachment; filename=\"{fallback}\"; filename*=UTF-8''{quote(filename, safe='')}"


def _pdf_url_fetcher(url: str, *args, **kwargs):
    """Allow only inline data: URIs (the embedded chart). Blocks SSRF via user-controlled HTML."""
    from weasyprint import default_url_fetcher

    if url.startswith("data:"):
        return default_url_fetcher(url, *args, **kwargs)
    raise ValueError(f"External resource blocked in PDF export: {url[:80]}")


# Rows rendered into a PDF table. Larger results are truncated with a visible note pointing to
# CSV/XLSX, which always contain every row (WeasyPrint gets slow on very long tables).
PDF_MAX_ROWS = 1000


def _e(value: Any) -> str:
    return html_lib.escape("" if value is None else str(value), quote=True)


def _pdf_cell(value: Any) -> str:
    """Human-readable, HTML-escaped table cell (datetimes, numbers, nested values)."""
    if value is None:
        return ""
    if isinstance(value, datetime):
        fmt = "%Y-%m-%d" if (value.hour, value.minute, value.second) == (0, 0, 0) else "%Y-%m-%d %H:%M"
        return _e(value.strftime(fmt))
    if isinstance(value, date):
        return _e(value.isoformat())
    if isinstance(value, (dict, list)):
        return _e(json.dumps(value, ensure_ascii=False, default=str))
    return _e(value)


def _export_pdf_bytes(
    rows: List[Dict[str, Any]],
    filename_base: str,
    tenant_name: Optional[str],
    date_from: datetime,
    date_to: datetime,
    chart_config: Optional[Dict[str, Any]] = None,
    *,
    report_metrics: Optional[List[str]] = None,
) -> Tuple[Iterable[bytes], str, Dict[str, str]]:
    from weasyprint import HTML

    chart_b64 = _matplotlib_chart_png(chart_config)
    chart_html = ""
    if chart_b64:
        chart_html = (
            f"<img src='data:image/png;base64,{chart_b64}' "
            f"style='max-width:100%; height: auto; margin-bottom: 18px;'/>"
        )

    metrics = report_metrics or []
    total_rows = len(rows)
    shown_rows = rows[:PDF_MAX_ROWS]
    truncation_note = ""
    if total_rows > len(shown_rows):
        truncation_note = (
            "<p style='color: #a33; margin: 0 0 12px 0;'>"
            f"Showing the first {len(shown_rows):,} of {total_rows:,} rows. "
            "Export as CSV or Excel to get every row.</p>"
        )

    if rows and not ("metric" in rows[0] and "value" in rows[0] and len(rows[0]) <= 2):
        raw_headers = list(rows[0].keys())
        headers = [_report_column_header(name, metrics) for name in raw_headers]
        table_rows = "".join(
            "<tr>"
            + "".join(f"<td>{_pdf_cell(r.get(h))}</td>" for h in raw_headers)
            + "</tr>"
            for r in shown_rows
        )
        table_head = "".join(f"<th>{_e(h)}</th>" for h in headers)
    else:
        table_head = "<th>Metric</th><th>Value</th>"
        table_rows = "".join(
            f"<tr><td>{_e(r.get('metric'))}</td><td>{_pdf_cell(r.get('value'))}</td></tr>"
            for r in shown_rows
        )

    subtitle = chart_config.get("subtitle") if chart_config else _format_date_range_subtitle(date_from, date_to)

    html = f"""
    <html>
      <head><meta charset="utf-8"></head>
      <body style="font-family: Arial, sans-serif; padding: 24px;">
        <h2 style="margin: 0 0 12px 0;">{_e(filename_base)}</h2>
        <p style="color: #555; margin: 0 0 6px 0;">
          Tenant: {_e(tenant_name or "Unknown")}<br/>
          Period: {_e(subtitle)}
        </p>
        <p style="color: #555; margin: 0 0 18px 0;">Generated at {datetime.utcnow().isoformat()}Z</p>
        {chart_html}
        {truncation_note}
        <table style="border-collapse: collapse; width: 100%;">
          <thead><tr>{table_head}</tr></thead>
          <tbody>{table_rows}</tbody>
        </table>
      </body>
    </html>
    """
    pdf_bytes = HTML(string=html, url_fetcher=_pdf_url_fetcher).write_pdf()
    return [pdf_bytes], "application/pdf", {}


_REPORT_TEMPLATES: Optional[List[Dict[str, Any]]] = None


def list_report_templates() -> List[Dict[str, Any]]:
    global _REPORT_TEMPLATES
    if _REPORT_TEMPLATES is None:
        templates_path = Path(__file__).resolve().parent.parent / "data" / "report_templates.json"
        with templates_path.open(encoding="utf-8") as handle:
            _REPORT_TEMPLATES = json.load(handle)
    return _REPORT_TEMPLATES
