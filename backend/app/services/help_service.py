from __future__ import annotations

import base64
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

HELP_META = {
    "title": "CCPulse User Guide",
    "subtitle": "Contact centre analytics — reports, live operations, and administration",
    "version": "1.0",
    "updated": "July 2026",
}

HELP_CHAPTERS: List[Dict[str, Any]] = [
    {
        "id": "getting-started",
        "title": "Getting started",
        "sections": [
            {
                "id": "sign-in",
                "title": "Signing in",
                "paragraphs": [
                    "Open CCPulse in your browser and sign in with your email and password. Your organisation may also offer Google or Microsoft single sign-on.",
                    "If multi-factor authentication (MFA) is enabled, enter the 6-digit code from your authenticator app after your password.",
                ],
                "image": {"src": "login.png", "alt": "CCPulse login screen", "caption": "Sign-in screen"},
                "bullets": [
                    "Minimum password length: 8 characters",
                    "Forgot password? Use the link on the login page to reset via email",
                    "First-time MFA setup is guided with a QR code scan",
                ],
            },
            {
                "id": "navigation",
                "title": "Navigation",
                "paragraphs": [
                    "The left sidebar is your main navigation. Sections can be collapsed; your preference is remembered between sessions.",
                ],
                "image": {"src": "sidebar.png", "alt": "CCPulse sidebar navigation", "caption": "Sidebar — Overview, Analytics, Dashboards, and Admin"},
                "bullets": [
                    "Overview — Executive leadership snapshot",
                    "Analytics — Live ops, agents, queues, reports, AI Assistant, and more",
                    "Dashboards — Full-screen preset displays (supervisor roles)",
                    "Admin — Connectors, users, business units (administrators only)",
                ],
            },
            {
                "id": "global-controls",
                "title": "Date range and filters",
                "paragraphs": [
                    "Most historical pages use the top bar to control the reporting period and scope of data.",
                ],
                "image": {"src": "topbar-filters.png", "alt": "Top bar with date range and filters", "caption": "Date range picker and global filters"},
                "bullets": [
                    "Date presets: Today, Yesterday, 7D, 30D, Month, or Custom",
                    "Filters: Connector, Queue, Agent, Channel (multi-select)",
                    "Use Select all / Unselect all within each filter panel",
                    "Changing the date range refreshes metrics on the current page",
                ],
            },
        ],
    },
    {
        "id": "analytics",
        "title": "Analytics pages",
        "sections": [
            {
                "id": "overview",
                "title": "Executive Overview",
                "paragraphs": [
                    "The home dashboard provides a leadership snapshot: volume, abandonment, handle time, service level, CSAT, and FCR with prior-period comparison.",
                ],
                "image": {"src": "overview.png", "alt": "Executive Overview dashboard", "caption": "Executive Overview — KPI cards, trends, and top agents"},
                "bullets": [
                    "KPI cards include sparklines and change vs. previous period",
                    "Click any agent in the top agents table to open the detail drawer",
                ],
            },
            {
                "id": "agents-queues",
                "title": "Agents, Queues, and Outbound",
                "bullets": [
                    "Agents — Leaderboard with sortable columns; agent detail drawer with trends and interactions",
                    "Queues — Per-queue KPIs, SLA trends, volume charts, and heatmaps",
                    "Outbound — Campaign list and drill-down performance with contact import (admin)",
                    "Dispositions — Outcome breakdown with donut chart and period comparison",
                    "Customer Experience — CSAT, NPS, FCR, repeat-contact analysis",
                ],
                "image": {"src": "agents.png", "alt": "Agents analytics page", "caption": "Agents page — leaderboard and performance metrics"},
            },
        ],
    },
    {
        "id": "report-builder",
        "title": "Report Builder",
        "sections": [
            {
                "id": "building-reports",
                "title": "Building a custom report",
                "paragraphs": [
                    "Report Builder lets you combine 80+ contact-centre metrics, choose how to group data, and preview charts and tables before saving or exporting.",
                ],
                "image": {"src": "report-builder.png", "alt": "Report Builder page", "caption": "Report Builder — metrics, group by, interval, and preview"},
                "bullets": [
                    "Start from a template, quick preset, or saved report",
                    "Select metrics by category or search; incompatible metrics are blocked automatically",
                    "Group by: Summary, Agent, Queue, Channel, Team, Date, Week, Month, and more",
                    "Interval control (30 min / Hour / Day / Week) appears for trend and heatmap metrics",
                    "Run, Save, and Export as CSV, XLSX, or PDF",
                ],
            },
            {
                "id": "compatibility",
                "title": "Metric compatibility rules",
                "paragraphs": [
                    "To prevent mathematically incorrect reports, CCPulse blocks incompatible metric combinations:",
                ],
                "table": {
                    "headers": ["Conflict", "Example"],
                    "rows": [
                        ["Interval vs period aggregate", "SLA Trend + monthly Service Level"],
                        ["Queue-level vs agent-level", "Queue Abandonment + Agent Occupancy"],
                        ["FCR lookback vs operational", "FCR Rate + Average Speed of Answer"],
                        ["Inbound vs outbound", "Inbound SLA + Outbound Dial Rate"],
                        ["Voice vs digital", "Voice Talk Time + Chat Volume"],
                    ],
                },
            },
            {
                "id": "compare-previous",
                "title": "Compare to previous period",
                "paragraphs": [
                    "When Group by is Summary and you have period aggregate KPIs (not trends), enable Compare to previous period to add _previous and _change_pct columns for each metric.",
                    "This option is disabled for interval/trend reports because bucketed time-series data uses a different comparison model.",
                ],
            },
        ],
    },
    {
        "id": "live-ops",
        "title": "Live Operations",
        "sections": [
            {
                "id": "realtime",
                "title": "Real-time monitoring",
                "paragraphs": [
                    "Live Operations shows near-real-time KPIs, queue status, agent presence, and activity feeds via WebSocket updates.",
                ],
                "image": {"src": "live-operations.png", "alt": "Live Operations dashboard", "caption": "Live Operations — configurable metric tiles and queue status"},
                "bullets": [
                    "Configure which metric tiles to show and drag to reorder",
                    "Set threshold alerts with colour tiers per metric",
                    "SLA achievement banner tracks progress against tenant targets",
                    "Agent presence is approximated from recent interactions unless a live connector provides true state",
                ],
            },
        ],
    },
    {
        "id": "dashboards",
        "title": "Dashboards and wallboard",
        "sections": [
            {
                "id": "preset-dashboards",
                "title": "Preset dashboards",
                "bullets": [
                    "Queue Health Monitor, Agent State Board, Service Level, Team Leaderboard",
                    "Volume and Capacity, Campaign Dialler, Outbound Performance",
                    "Open in a new tab as full-screen displays for supervisor roles",
                ],
            },
            {
                "id": "dashboard-builder",
                "title": "Dashboard Builder",
                "bullets": [
                    "Create custom metric dashboards with filters",
                    "Launch full-screen display mode with auto-refresh (default 30 seconds)",
                    "Viewers can refresh; analysts and above can create and edit",
                ],
            },
            {
                "id": "wallboard",
                "title": "Wallboard",
                "paragraphs": [
                    "The wallboard (/wallboard) is optimised for large monitors: KPI strip, queue grid, and recent interactions ticker with tenant clock.",
                ],
            },
        ],
    },
    {
        "id": "admin",
        "title": "Administration",
        "sections": [
            {
                "id": "connectors",
                "title": "Connectors and data",
                "paragraphs": [
                    "Administrators connect CCPulse to Aircall or Amazon Connect. At least one active connector is required before analytics data appears.",
                ],
                "image": {"src": "admin-connectors.png", "alt": "Admin connectors page", "caption": "Admin — Connectors configuration"},
                "bullets": [
                    "Add connector, test credentials, sync historical data",
                    "Configure webhook URL in your CCaaS platform",
                    "Manage disposition codes, users, and business units",
                ],
            },
            {
                "id": "roles",
                "title": "Roles and access",
                "table": {
                    "headers": ["Role", "Typical access"],
                    "rows": [
                        ["Admin", "Full configuration and all analytics"],
                        ["Supervisor", "Live ops, reports, dashboards, AI Assistant"],
                        ["Analyst", "Reports, dashboards, deep-dive analytics"],
                        ["Viewer", "Read-only analytics; cannot save or export reports"],
                        ["Agent", "My Performance only (requires linked Agent ID)"],
                    ],
                },
            },
            {
                "id": "business-units",
                "title": "Business units",
                "paragraphs": [
                    "Business units scope which data restricted users can see. This is applied automatically — there is no Business Unit filter in the top bar.",
                    "Admins and users with no BU assignment see all tenant data. Real-time views do not yet apply BU scoping.",
                ],
            },
        ],
    },
]


def _help_images_dir() -> Path:
    candidates = [
        Path(__file__).resolve().parent.parent / "static" / "help" / "images",
        Path(__file__).resolve().parents[3] / "frontend" / "public" / "help" / "images",
    ]
    for path in candidates:
        if path.exists():
            return path
    return candidates[0]


def _image_data_uri(filename: str) -> Optional[str]:
    path = _help_images_dir() / filename
    if not path.exists():
        return None
    encoded = base64.b64encode(path.read_bytes()).decode("ascii")
    return f"data:image/png;base64,{encoded}"


def _render_list(items: List[str]) -> str:
    if not items:
        return ""
    return "<ul>" + "".join(f"<li>{item}</li>" for item in items) + "</ul>"


def _render_table(table: Dict[str, Any]) -> str:
    headers = table.get("headers") or []
    rows = table.get("rows") or []
    head = "".join(f"<th>{h}</th>" for h in headers)
    body = "".join(
        "<tr>" + "".join(f"<td>{cell}</td>" for cell in row) + "</tr>"
        for row in rows
    )
    return f"<table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>"


def _render_section(section: Dict[str, Any]) -> str:
    parts = [f'<h3 id="{section["id"]}">{section["title"]}</h3>']
    for paragraph in section.get("paragraphs") or []:
        parts.append(f"<p>{paragraph}</p>")
    image = section.get("image")
    if image:
        src = _image_data_uri(image.get("src", ""))
        if src:
            parts.append(
                f'<figure><img src="{src}" alt="{image.get("alt", "")}" style="width:100%;border-radius:12px;border:1px solid #e2e8f0;"/>'
                f'<figcaption>{image.get("caption", "")}</figcaption></figure>'
            )
    parts.append(_render_list(section.get("bullets") or []))
    if section.get("table"):
        parts.append(_render_table(section["table"]))
    return "\n".join(parts)


def build_help_guide_html() -> str:
    generated = datetime.now(timezone.utc).strftime("%d %b %Y %H:%M UTC")
    body_parts = [
        f"<h1>{HELP_META['title']}</h1>",
        f"<p class='meta'>{HELP_META['subtitle']}<br/>Version {HELP_META['version']} · Updated {HELP_META['updated']}<br/>Generated {generated}</p>",
    ]
    for chapter in HELP_CHAPTERS:
        body_parts.append(f'<h2 id="{chapter["id"]}">{chapter["title"]}</h2>')
        for section in chapter.get("sections") or []:
            body_parts.append(_render_section(section))

    return f"""
    <html>
      <head>
        <meta charset="utf-8" />
        <style>
          @page {{ margin: 1.8cm; }}
          body {{ font-family: Arial, Helvetica, sans-serif; color: #0f172a; font-size: 11pt; line-height: 1.5; }}
          h1 {{ color: #1A3A6B; font-size: 24pt; margin-bottom: 6px; }}
          h2 {{ color: #1A3A6B; font-size: 16pt; margin-top: 28px; border-bottom: 2px solid #e2e8f0; padding-bottom: 4px; }}
          h3 {{ color: #334155; font-size: 13pt; margin-top: 18px; }}
          p.meta {{ color: #64748b; margin-bottom: 24px; }}
          p {{ margin: 8px 0; }}
          ul {{ margin: 8px 0 8px 18px; }}
          li {{ margin-bottom: 4px; }}
          figure {{ margin: 14px 0; page-break-inside: avoid; }}
          figcaption {{ font-size: 9pt; color: #64748b; margin-top: 6px; }}
          table {{ width: 100%; border-collapse: collapse; margin: 12px 0; font-size: 10pt; }}
          th, td {{ border: 1px solid #e2e8f0; padding: 8px; text-align: left; }}
          th {{ background: #f8fafc; }}
        </style>
      </head>
      <body>
        {''.join(body_parts)}
      </body>
    </html>
    """


def render_help_guide_pdf() -> bytes:
    from weasyprint import HTML

    html = build_help_guide_html()
    return HTML(string=html).write_pdf()
