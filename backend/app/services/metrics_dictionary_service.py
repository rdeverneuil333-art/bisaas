from __future__ import annotations

from datetime import datetime, timezone
from html import escape
from typing import Any, Dict, List

from app.metrics.dictionary_content import get_dictionary_payload


def _render_table(headers: List[str], rows: List[List[str]]) -> str:
    head = "".join(f"<th>{escape(h)}</th>" for h in headers)
    body = "".join(
        "<tr>" + "".join(f"<td>{escape(str(cell))}</td>" for cell in row) + "</tr>" for row in rows
    )
    return f"<table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>"


def _render_metric_table(metrics: List[Dict[str, Any]]) -> str:
    rows: List[List[str]] = []
    for metric in metrics:
        formula = metric.get("formula") or ""
        notes = metric.get("notes") or ""
        if notes:
            formula = f"{formula} — {notes}"
        rows.append(
            [
                metric.get("id") or "",
                metric.get("label") or "",
                metric.get("unit") or "",
                metric.get("surfaces") or "",
                formula,
                metric.get("scope") or "",
            ]
        )
    return _render_table(
        ["Metric ID", "Display name", "Unit", "Where used", "Definition / formula", "Scope & filters"],
        rows,
    )


def build_metrics_dictionary_html() -> str:
    payload = get_dictionary_payload()
    meta = payload["meta"]
    generated = datetime.now(timezone.utc).strftime("%d %b %Y %H:%M UTC")
    body_parts = [
        f"<h1>{escape(meta['title'])}</h1>",
        (
            f"<p class='meta'>{escape(meta['subtitle'])}<br/>"
            f"Version {escape(meta['version'])} · Updated {escape(meta['updated'])}<br/>"
            f"Generated {generated}</p>"
        ),
    ]

    for section in payload.get("intro_sections") or []:
        body_parts.append(f"<h2 id='{escape(section['id'])}'>{escape(section['title'])}</h2>")
        for paragraph in section.get("paragraphs") or []:
            body_parts.append(f"<p>{escape(paragraph)}</p>")

    body_parts.append("<h2 id='historical-metrics'>Historical metrics</h2>")
    body_parts.append(
        f"<p>{payload['counts']['historical']} metrics from the MetricsEngine catalog "
        f"(Report Builder, Overview, Dashboards, analytics pages).</p>"
    )
    by_category: Dict[str, List[Dict[str, Any]]] = {}
    for metric in payload.get("historical_metrics") or []:
        by_category.setdefault(metric["category"], []).append(metric)
    for category in payload.get("categories") or []:
        metrics = by_category.get(category)
        if not metrics:
            continue
        body_parts.append(f"<h3>{escape(category)}</h3>")
        body_parts.append(_render_metric_table(metrics))

    body_parts.append("<h2 id='live-metrics'>Live Operations metrics</h2>")
    body_parts.append(
        f"<p>{payload['counts']['realtime']} live-only or live-tile metrics "
        f"(today in the tenant time zone → now, webhook_recompute snapshot).</p>"
    )
    live_by_category: Dict[str, List[Dict[str, Any]]] = {}
    for metric in payload.get("realtime_metrics") or []:
        live_by_category.setdefault(metric["category"], []).append(metric)
    for category in sorted(live_by_category.keys()):
        body_parts.append(f"<h3>{escape(category)}</h3>")
        body_parts.append(_render_metric_table(live_by_category[category]))

    body_parts.append("<h2 id='live-mapping'>Historical → Live KPI mapping</h2>")
    body_parts.append(
        _render_table(
            ["Historical metric ID", "Live KPI key", "Notes"],
            [[row["historical"], row["live"], row["notes"]] for row in payload.get("live_metric_map") or []],
        )
    )

    body_parts.append("<h2 id='tenant-settings'>Tenant settings affecting metrics</h2>")
    body_parts.append(
        _render_table(
            ["Setting", "Affects", "Typical default"],
            [
                [row["setting"], row["affects"], row["default"]]
                for row in payload.get("tenant_settings") or []
            ],
        )
    )

    return f"""
    <html>
      <head>
        <meta charset="utf-8" />
        <style>
          @page {{ margin: 1.5cm; size: A4 landscape; }}
          body {{ font-family: Arial, Helvetica, sans-serif; color: #0f172a; font-size: 9pt; line-height: 1.4; }}
          h1 {{ color: #1A3A6B; font-size: 20pt; margin-bottom: 6px; }}
          h2 {{ color: #1A3A6B; font-size: 14pt; margin-top: 24px; border-bottom: 2px solid #e2e8f0; padding-bottom: 4px; page-break-after: avoid; }}
          h3 {{ color: #334155; font-size: 11pt; margin-top: 16px; page-break-after: avoid; }}
          p.meta {{ color: #64748b; margin-bottom: 20px; }}
          p {{ margin: 6px 0; }}
          table {{ width: 100%; border-collapse: collapse; margin: 10px 0 18px; font-size: 8pt; page-break-inside: auto; }}
          tr {{ page-break-inside: avoid; page-break-after: auto; }}
          th, td {{ border: 1px solid #e2e8f0; padding: 5px 6px; text-align: left; vertical-align: top; }}
          th {{ background: #f8fafc; }}
          td:nth-child(5) {{ max-width: 280px; word-wrap: break-word; }}
        </style>
      </head>
      <body>
        {''.join(body_parts)}
      </body>
    </html>
    """


def render_metrics_dictionary_pdf() -> bytes:
    from weasyprint import HTML

    html = build_metrics_dictionary_html()
    return HTML(string=html).write_pdf()
