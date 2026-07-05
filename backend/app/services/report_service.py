from __future__ import annotations

import base64
import csv
import io
import json
from datetime import datetime
from typing import Any, Dict, Iterable, List, Optional, Tuple

import matplotlib

matplotlib.use("Agg")
import matplotlib.dates as mdates
import matplotlib.pyplot as plt

from sqlalchemy import and_, case, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Interaction, Queue, SavedReport, Tenant
from app.services.metrics_engine import MetricFilters, MetricsEngine
from app.services.bu_access_service import BUAccessService

NAVY = "#1A3A6B"
DISTRIBUTION_METRICS = frozenset({"csat_distribution", "handle_time_distribution"})
TIME_DIMENSIONS = frozenset({"date", "hour"})
CATEGORICAL_DIMENSIONS = frozenset({"agent", "queue", "channel", "team", "disposition"})

METRIC_LABELS: Dict[str, str] = {
    "total_interactions": "Total Interactions",
    "calls_offered": "Calls Offered",
    "calls_answered": "Calls Answered",
    "abandoned_count": "Abandoned Calls",
    "abandon_rate": "Abandon Rate",
    "avg_handle_time": "Average Handle Time",
    "avg_speed_of_answer": "Average Speed of Answer",
    "csat_avg": "CSAT Score",
    "fcr_rate": "FCR Rate",
    "nps_avg": "NPS Score",
    "transfer_rate": "Transfer Rate",
    "throughput_per_hour": "Contacts per Hour",
    "service_level": "Service Level",
    "csat_distribution": "CSAT Distribution",
    "handle_time_distribution": "Handle Time Distribution",
}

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
    return METRIC_LABELS.get(name, name.replace("_", " ").title())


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
        return str(row.get("disposition") or row.get("resolution_status") or "Unknown")
    return "Unknown"


def _row_timestamp(row: Dict[str, Any], group_by: str, date_from: datetime) -> str:
    if group_by == "date":
        raw = row.get("date")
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
        skip = {"agent_id", "agent_name", "queue_id", "queue_name", "channel", "team_name", "date", "hour", "metric", "value"}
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
            "x_label": "Date" if group_by == "date" else "Hour",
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


def _metric_columns() -> Dict[str, Any]:
    """SQL expressions for supported report metrics (single aggregate)."""
    answered = func.sum(case((Interaction.answered_at.isnot(None), 1), else_=0))
    return {
        "total_interactions": func.count().label("total_interactions"),
        "calls_offered": func.count().label("calls_offered"),
        "calls_answered": answered.label("calls_answered"),
        "abandoned_count": func.sum(case((Interaction.abandoned.is_(True), 1), else_=0)).label("abandoned_count"),
        "abandon_rate": (
            func.sum(case((Interaction.abandoned.is_(True), 1), else_=0)) * 100.0 / func.nullif(func.count(), 0)
        ).label("abandon_rate"),
        "avg_handle_time": func.avg(Interaction.duration_seconds).label("avg_handle_time"),
        "avg_speed_of_answer": func.avg(Interaction.queue_time_seconds).label("avg_speed_of_answer"),
        "csat_avg": func.avg(Interaction.csat_score).label("csat_avg"),
        "fcr_rate": (
            func.sum(case((Interaction.fcr.is_(True), 1), else_=0)) * 100.0 / func.nullif(func.count(), 0)
        ).label("fcr_rate"),
        "nps_avg": func.avg(Interaction.nps_score).label("nps_avg"),
        "transfer_rate": (
            func.sum(case((Interaction.transferred.is_(True), 1), else_=0)) * 100.0 / func.nullif(func.count(), 0)
        ).label("transfer_rate"),
        "throughput_per_hour": func.count().label("throughput_per_hour"),
    }


def _bucket_expression(group_by: str, session: AsyncSession) -> Any:
    dialect = session.bind.dialect.name
    if group_by == "date":
        if dialect == "sqlite":
            return func.strftime("%Y-%m-%d", Interaction.started_at).label("date")
        return func.date_trunc("day", Interaction.started_at).label("date")
    if group_by == "hour":
        if dialect == "sqlite":
            return func.strftime("%H", Interaction.started_at).label("hour")
        return func.extract("hour", Interaction.started_at).label("hour")
    return None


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
    metric_cols = _metric_columns()
    hours = max((date_to - date_from).total_seconds() / 3600.0, 1e-9)

    select_cols: List[Any] = []
    group_cols: List[Any] = []

    if group_by == "agent":
        select_cols = [
            Interaction.agent_id.label("agent_id"),
            func.max(Interaction.agent_name).label("agent_name"),
        ]
        group_cols = [Interaction.agent_id]
    elif group_by == "queue":
        select_cols = [
            Interaction.queue_id.label("queue_id"),
            func.max(Interaction.queue_name).label("queue_name"),
        ]
        group_cols = [Interaction.queue_id]
    elif group_by == "channel":
        select_cols = [Interaction.channel.label("channel")]
        group_cols = [Interaction.channel]
    elif group_by == "date":
        bucket = _bucket_expression("date", session)
        select_cols = [bucket]
        group_cols = [bucket]
    elif group_by == "hour":
        bucket = _bucket_expression("hour", session)
        select_cols = [bucket]
        group_cols = [bucket]
    elif group_by == "disposition":
        select_cols = [Interaction.disposition_name.label("disposition_name")]
        group_cols = [Interaction.disposition_name]
    else:
        raise ValueError(f"Unsupported group_by: {group_by}")

    for metric_name in metrics:
        if metric_name not in metric_cols:
            continue
        if metric_name == "throughput_per_hour":
            select_cols.append((func.count() / hours).label("throughput_per_hour"))
        else:
            select_cols.append(metric_cols[metric_name])

    stmt = (
        select(*select_cols)
        .where(
            Interaction.tenant_id == tenant_id,
            Interaction.started_at >= date_from,
            Interaction.started_at < date_to,
        )
        .group_by(*group_cols)
    )
    if group_by == "agent":
        stmt = stmt.where(Interaction.agent_id.isnot(None))
    if group_by == "queue":
        stmt = stmt.where(Interaction.queue_id.isnot(None))
    if group_by == "disposition":
        stmt = stmt.where(Interaction.disposition_name.isnot(None))

    if user is not None:
        stmt = await bu.apply_bu_filter(stmt, user, Interaction, session)

    rows = (await session.execute(stmt)).mappings().all()
    return [dict(row) for row in rows]


async def run_report(report: SavedReport, tenant_id, session: AsyncSession, *, user=None) -> List[Dict[str, Any]]:
    config = report.config or {}
    metrics = config.get("metrics") or []
    group_by = config.get("group_by")
    date_from, date_to = _get_date_range_from_report(report)

    if group_by in ("agent", "queue", "channel", "date", "hour", "disposition"):
        return await _run_grouped_report(report, tenant_id, session, user=user)

    # Summary row: one row with each metric as a column.
    if group_by is None and metrics:
        metric_cols = _metric_columns()
        select_cols = []
        for metric_name in metrics:
            if metric_name in metric_cols:
                if metric_name == "throughput_per_hour":
                    hours = max((date_to - date_from).total_seconds() / 3600.0, 1e-9)
                    select_cols.append((func.count() / hours).label(metric_name))
                else:
                    select_cols.append(metric_cols[metric_name])
        if select_cols:
            stmt = select(*select_cols).where(
                Interaction.tenant_id == tenant_id,
                Interaction.started_at >= date_from,
                Interaction.started_at < date_to,
            )
            if user is not None:
                stmt = await BUAccessService().apply_bu_filter(stmt, user, Interaction, session)
            row = (await session.execute(stmt)).mappings().one()
            return [dict(row)]

    # Legacy: one row per metric.
    filters = MetricFilters(date_from=date_from, date_to=date_to)
    engine = MetricsEngine(session)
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
) -> Tuple[Iterable[bytes], str, Dict[str, str]]:
    data = await run_report(report, tenant_id, session)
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
