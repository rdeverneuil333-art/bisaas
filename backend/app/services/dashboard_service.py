from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import SavedDashboard
from app.metrics.service_level import SL_METHODS, is_valid_method
from app.metrics.catalog import METRIC_BY_ID, get_metric_label
from app.services.tenant_time import local_day_bounds, tenant_zone_name
from app.services.metrics_engine import MetricFilters, MetricsEngine

DONUT_COLORS = ["#1A3A6B", "#2563eb", "#3b82f6", "#60a5fa", "#93c5fd", "#cbd5e1"]

DISTRIBUTION_METRICS = frozenset(m.id for m in METRIC_BY_ID.values() if m.distribution)
BAR_LIST_METRICS = frozenset(
    {
        "agent_ranking",
        "top_dispositions",
        "disposition_by_agent",
        "disposition_by_queue",
        "repeat_contact_by_queue",
        "repeat_contact_by_channel",
    }
)
TIME_METRICS = frozenset(
    {
        "avg_handle_time",
        "avg_talk_time",
        "avg_hold_time",
        "avg_wrap_time",
        "avg_queue_time",
        "avg_speed_of_answer",
        "avg_ring_time",
        "longest_wait_time",
        "avg_outbound_handle_time",
    }
)
RING_METRICS = frozenset(
    {
        "abandon_rate",
        "transfer_rate",
        "repeat_contact_rate",
        "answer_rate",
        "service_level",
        "sla_compliance",
        "escalation_rate",
        "fcr_rate",
        "survey_response_rate",
        "agent_occupancy",
        "contact_rate",
        "right_party_contact_rate",
        "outbound_voicemail_rate",
        "outbound_no_answer_rate",
        "outbound_busy_rate",
        "outbound_invalid_number_rate",
        "outbound_network_failure_rate",
        "list_penetration",
        "conversion_rate",
        "voicemail_rate",
        "true_abandon_rate",
    }
)
SCORE_METRICS = frozenset({"nps_score", "nps_avg"})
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

SL_METRIC_IDS = {"service_level", "sla_compliance", "sla_trend"}

REALTIME_METRIC_MAP = {
    "total_interactions": "calls_today",
    "calls_offered": "calls_offered",
    "calls_answered": "calls_answered",
    "abandon_rate": "abandon_rate_today",
    "avg_handle_time": "avg_handle_time_today",
    "service_level": "sla_today",
    "avg_speed_of_answer": "avg_speed_of_answer",
}


def _today_range(tz_name: str = "UTC") -> Tuple[datetime, datetime]:
    """Tenant-local midnight to now, the same window as the live snapshot."""
    now = datetime.now(timezone.utc)
    start, _ = local_day_bounds(tz_name, now)
    return start, now


def _filters_from_config(config: Dict[str, Any], tz_name: str = "UTC") -> MetricFilters:
    date_from, date_to = _today_range(tz_name)
    raw = config.get("filters") or {}
    return MetricFilters(
        date_from=date_from,
        date_to=date_to,
        agent_ids=raw.get("agent_ids") or None,
        queue_ids=raw.get("queue_ids") or None,
        channels=raw.get("channels") or None,
        connector_ids=raw.get("connector_ids") or None,
        campaign_ids=raw.get("campaign_ids") or None,
        service_level_method=config.get("service_level_method") if is_valid_method(config.get("service_level_method")) else None,
    )


def resolve_widget_type(metric_id: str) -> str:
    metric = METRIC_BY_ID.get(metric_id)
    if metric and metric.distribution:
        return "donut"
    if metric_id == "csat_avg":
        return "gauge"
    if metric_id in BAR_LIST_METRICS:
        return "bar"
    if metric_id in TREND_METRICS or metric_id in HEATMAP_METRICS:
        return "bar"
    if metric_id in RING_METRICS or metric_id.endswith("_rate"):
        return "ring"
    if metric_id in TIME_METRICS:
        return "kpi_duration"
    if metric_id in SCORE_METRICS:
        return "kpi_score"
    return "kpi_count"


def _donut_data(raw: Any) -> List[Dict[str, Any]]:
    if isinstance(raw, dict):
        if "scores" in raw and "values" in raw:
            return [
                {
                    "label": str(score),
                    "value": float(count),
                    "color": DONUT_COLORS[i % len(DONUT_COLORS)],
                }
                for i, (score, count) in enumerate(zip(raw["scores"], raw["values"]))
            ]
        if "buckets" in raw and "values" in raw:
            return [
                {
                    "label": str(label),
                    "value": float(count),
                    "color": DONUT_COLORS[i % len(DONUT_COLORS)],
                }
                for i, (label, count) in enumerate(zip(raw["buckets"], raw["values"]))
            ]
    if isinstance(raw, list):
        return [
            {
                "label": str(
                    item.get("disposition_name") or item.get("label") or item.get("agent_name") or "Unknown"
                ),
                "value": float(item.get("count") or item.get("value") or 0),
                "color": DONUT_COLORS[i % len(DONUT_COLORS)],
            }
            for i, item in enumerate(raw[:12])
        ]
    return []


def _heatmap_bar_data(raw: Any) -> List[Dict[str, Any]]:
    if not isinstance(raw, dict) or "values" not in raw:
        return []
    days = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
    matrix = raw.get("values") or []
    points: List[Dict[str, Any]] = []
    for dow, row in enumerate(matrix):
        for hour, value in enumerate(row):
            if float(value or 0) > 0:
                points.append({"label": f"{days[dow % 7]} {hour:02d}:00", "value": float(value)})
    points.sort(key=lambda p: p["value"], reverse=True)
    return points[:12]


def _bar_data(metric_id: str, raw: Any) -> List[Dict[str, Any]]:
    if metric_id in HEATMAP_METRICS:
        return _heatmap_bar_data(raw)
    if isinstance(raw, dict) and "buckets" in raw:
        return [
            {"label": str(item.get("key", "")), "value": float(item.get("value") or 0)}
            for item in (raw.get("buckets") or [])[:24]
        ]
    if metric_id == "agent_ranking" and isinstance(raw, dict):
        return [
            {"label": str(item.get("agent_id", "Unknown")), "value": float(item.get("value") or 0)}
            for item in (raw.get("agents") or [])[:10]
        ]
    if isinstance(raw, list):
        if metric_id == "disposition_by_agent":
            totals: Dict[str, float] = defaultdict(float)
            labels: Dict[str, str] = {}
            for row in raw:
                key = str(row.get("agent_id") or "unknown")
                labels[key] = str(row.get("agent_name") or key)
                totals[key] += float(row.get("count") or 0)
            ranked = sorted(totals.items(), key=lambda x: x[1], reverse=True)[:10]
            return [{"label": labels[k], "value": v} for k, v in ranked]
        if metric_id == "disposition_by_queue":
            totals = defaultdict(float)
            labels: Dict[str, str] = {}
            for row in raw:
                key = str(row.get("queue_id") or "unknown")
                labels[key] = str(row.get("queue_name") or key)
                totals[key] += float(row.get("count") or 0)
            ranked = sorted(totals.items(), key=lambda x: x[1], reverse=True)[:10]
            return [{"label": labels[k], "value": v} for k, v in ranked]
        if metric_id in ("repeat_contact_by_queue", "repeat_contact_by_channel"):
            return [
                {
                    "label": str(item.get("label") or "Unknown"),
                    "value": float(item.get("count") or item.get("value") or 0),
                }
                for item in raw[:10]
            ]
        return [
            {
                "label": str(item.get("disposition_name") or item.get("label") or "Unknown"),
                "value": float(item.get("count") or item.get("value") or 0),
            }
            for item in raw[:10]
        ]
    return []


def _scalar_value(raw: Any) -> float:
    if isinstance(raw, (int, float)):
        return float(raw)
    if isinstance(raw, dict) and "value" in raw:
        return float(raw["value"] or 0)
    return 0.0


def _has_filters(filters: Optional[MetricFilters]) -> bool:
    if filters is None:
        return False
    return any(
        getattr(filters, name, None)
        for name in ("agent_ids", "queue_ids", "channels", "connector_ids", "campaign_ids", "list_ids")
    )


def build_widget(metric_id: str, raw: Any, filters: Optional[MetricFilters] = None) -> Dict[str, Any]:
    label = get_metric_label(metric_id)
    widget_type = resolve_widget_type(metric_id)
    widget: Dict[str, Any] = {
        "metric_id": metric_id,
        "title": label,
        "widget_type": widget_type,
        # The live snapshot is unfiltered: only an unfiltered widget may be overlaid with it.
        "realtime_key": None if _has_filters(filters) else REALTIME_METRIC_MAP.get(metric_id),
    }
    if metric_id in SL_METRIC_IDS:
        method = getattr(filters, "service_level_method", None) if filters is not None else None
        if method and widget["realtime_key"]:
            # The live snapshot carries every calculation: overlay the one this dashboard selected.
            widget["realtime_key"] = f"sla_today__{method}"
        widget["service_level_method"] = method
        if method:
            widget["title"] = f"{label} ({SL_METHODS[method]['label']})"

    if widget_type == "donut":
        widget["data"] = _donut_data(raw)
        widget["value"] = sum(d["value"] for d in widget["data"])
    elif widget_type == "bar":
        widget["data"] = _bar_data(metric_id, raw)
        widget["value"] = sum(d["value"] for d in widget["data"])
    elif widget_type == "gauge":
        widget["value"] = _scalar_value(raw)
        widget["min"] = 0
        widget["max"] = 5
        widget["thresholds"] = [
            {"value": 3, "color": "#dc2626"},
            {"value": 4, "color": "#d97706"},
            {"value": 4.5, "color": "#16a34a"},
        ]
    elif widget_type == "ring":
        widget["value"] = _scalar_value(raw)
        widget["max"] = 100
    elif widget_type == "kpi_duration":
        widget["value"] = _scalar_value(raw)
        widget["unit"] = "seconds"
    elif widget_type == "kpi_score":
        widget["value"] = _scalar_value(raw)
        widget["unit"] = "score"
    else:
        widget["value"] = _scalar_value(raw)
        widget["unit"] = "count"

    return widget


async def refresh_dashboard(
    dashboard: SavedDashboard,
    tenant_id,
    session: AsyncSession,
    *,
    user=None,
) -> Dict[str, Any]:
    config = dashboard.config or {}
    metrics = config.get("metrics") or []
    tz_name = await tenant_zone_name(session, tenant_id)
    filters = _filters_from_config(config, tz_name)
    engine = MetricsEngine(session)
    widgets: List[Dict[str, Any]] = []
    date_from, date_to = filters.date_from, filters.date_to

    for metric_id in metrics:
        if metric_id not in METRIC_BY_ID:
            continue
        try:
            raw = await engine.compute(metric_id, tenant_id, filters, user=user)
            widgets.append(build_widget(metric_id, raw, filters))
        except Exception:
            widgets.append(
                {
                    "metric_id": metric_id,
                    "title": get_metric_label(metric_id),
                    "widget_type": "kpi_count",
                    "value": 0,
                    "unit": "count",
                    "error": True,
                }
            )

    return {
        "dashboard_id": str(dashboard.dashboard_id),
        "name": dashboard.name,
        "refreshed_at": datetime.now(timezone.utc).isoformat(),
        "date_from": date_from.isoformat(),
        "date_to": date_to.isoformat(),
        "refresh_interval_seconds": int(config.get("refresh_interval_seconds") or 30),
        "widgets": widgets,
    }
