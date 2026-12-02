"""User Guide content — mirrored for PDF generation (keep in sync with frontend/lib/helpGuideContent.ts)."""

from __future__ import annotations

from typing import Any, Dict, List

HELP_META = {
    "title": "CCPulse User Guide",
    "subtitle": "Contact centre analytics — reports, live operations, and administration",
    "version": "1.1",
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
                    "My Performance — Agent-only view of personal KPIs and recent interactions (requires linked Agent ID)",
                    "Analytics — Live Operations, agents, queues, outbound, dispositions, CX, Report Builder, Dashboard Builder, AI Assistant",
                    "Dashboards — Full-screen preset wall displays (supervisor roles)",
                    "Wallboard — Large-format KPI strip and queue grid",
                    "Admin — Connectors, disposition codes, users, business units, simulation (administrators only)",
                    "Help — User Guide and Metrics Dictionary (with PDF downloads)",
                    "Settings — Account settings (MFA status, app version)",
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
                    "Business unit scoping is applied automatically for restricted users — there is no BU filter in the top bar",
                ],
            },
            {
                "id": "account-settings",
                "title": "Account settings",
                "paragraphs": ["Open Settings from the sidebar footer to manage your account."],
                "bullets": [
                    "View MFA status and when MFA was last verified",
                    "Disable MFA (requires current password and authenticator code)",
                    "See the installed application version",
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
                    "Metrics use unified definitions — AHT is talk + hold + wrap; Calls Offered counts inbound interactions only",
                ],
            },
            {
                "id": "agents-queues",
                "title": "Agents, Queues, and Outbound",
                "bullets": [
                    "Agents — Leaderboard with sortable columns; agent detail drawer with trends and interactions",
                    "Queues — Per-queue KPIs, SLA trends, volume charts, and heatmaps (respects business unit filters)",
                    "Outbound — Campaign list and drill-down performance with contact import (admin)",
                    "Dispositions — Outcome breakdown with donut chart and period comparison",
                    "Customer Experience — CSAT, NPS, FCR, repeat-contact analysis",
                ],
                "image": {"src": "agents.png", "alt": "Agents analytics page", "caption": "Agents page — leaderboard and performance metrics"},
            },
            {
                "id": "ai-assistant",
                "title": "AI Assistant",
                "paragraphs": [
                    "Ask natural-language questions about your contact-centre data. The assistant returns answers based on your tenant's metrics and can suggest follow-up questions.",
                ],
                "bullets": [
                    "Available to supervisor, analyst, and admin roles",
                    "Use suggested prompts or type your own question",
                    "Copy answers or provide thumbs-up/down feedback",
                ],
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
                    "Report Builder lets you combine 85+ contact-centre metrics, choose how to group data, and preview charts and tables before saving or exporting.",
                ],
                "image": {"src": "report-builder.png", "alt": "Report Builder page", "caption": "Report Builder — metrics, group by, interval, and preview"},
                "bullets": [
                    "Start from a template, quick preset, or saved report",
                    "Select metrics by category or search; incompatible metrics are blocked automatically",
                    "Group by: Summary, Agent, Queue, Channel, Team, Date, Week, Month, and more",
                    "Interval control (30 min / Hour / Day / Week) appears for trend and heatmap metrics",
                    "Run, Save, and Export as CSV, XLSX, or PDF",
                    "Version history — restore earlier saved configurations for any saved report",
                    "Schedule — optional email delivery on daily, weekly, or monthly cadence",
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
                    "Live Operations shows near-real-time KPIs for today (UTC midnight → now), queue status, agent presence, and activity feeds via WebSocket updates.",
                ],
                "image": {"src": "live-operations.png", "alt": "Live Operations dashboard", "caption": "Live Operations — configurable metric tiles and queue status"},
                "bullets": [
                    "Four configurable sections: Agents Right Now, Inbound Right Now, Performance Today, Current Call Activity",
                    "Show/hide and reorder metric tiles and entire sections from the configuration panel",
                    "Set threshold alerts with colour tiers per metric (green / amber / red)",
                    "SLA Achievement banner tracks met, borderline, and missed bands against tenant targets",
                ],
            },
            {
                "id": "live-metrics",
                "title": "Key live metrics",
                "paragraphs": [
                    "Live tiles use precise definitions that may differ from historical Report Builder metrics for the same label:",
                ],
                "table": {
                    "headers": ["Tile", "Definition"],
                    "rows": [
                        ["Waiting", "Pre-answer only — open, not abandoned, not yet answered"],
                        ["Active Calls", "All open interactions today (includes in-progress answered calls)"],
                        ["Calls Abandoned", "True abandons today (inbound, exceeds short-abandon threshold)"],
                        ["True Abandon Rate", "True abandons ÷ (calls offered − short abandons)"],
                        ["Abandon Rate (Historical)", "Engine abandon_rate for today — all abandons ÷ all interactions"],
                        ["Service Level (Live)", "Inbound answered within target ÷ the denominator of the selected Service Level calculation (answered, offered, or offered minus short abandons); per-queue target, else tenant SLA seconds; capped at 100%"],
                        ["Answered Within Service Level", "Count of inbound calls answered within tenant SLA seconds"],
                        ["SLA Today (Historical)", "Per-queue sla_target_seconds; selected Service Level calculation"],
                        ["Avg Handle Time", "Talk + hold + wrap on completed interactions today"],
                        ["On Call / Unavailable", "Agent states approximated from recent interactions"],
                    ],
                },
            },
            {
                "id": "live-sla-settings",
                "title": "Live SLA configuration",
                "paragraphs": [
                    "Administrators configure live SLA targets under Admin → Platform Settings, or directly from Live Operations via the SLA settings modal.",
                ],
                "bullets": [
                    "realtime_sla_seconds — answer-time target for Service Level (Live) and Answered Within Service Level",
                    "realtime_sla_percent — target percentage shown on the SLA Achievement banner",
                    "short_abandon_seconds — abandons at or below this threshold are excluded from live SLA denominator and counted as Short Abandoned",
                    "Per-queue sla_target_seconds (queue configuration) is the target for SLA Today (Historical) and, where set, Service Level (Live)",
                    "Default Service Level calculation — answered within target ÷ answered, ÷ offered, or ÷ (offered − short abandons); dashboards, reports, the wallboard and each viewer can pick another",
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
                "paragraphs": [
                    "Dashboard Builder (under Analytics) lets you create custom metric dashboards that refresh automatically in display mode.",
                ],
                "bullets": [
                    "Pick metrics from the full catalog; preview widgets before launching",
                    "Apply page-local slicers: Queue, Agent, Channel, Connector",
                    "Save, load, delete, and launch dashboards in a new tab (/display/{id})",
                    "Display mode auto-refreshes every 30 seconds with today's data",
                    "Historical metrics overlay live KPIs where mapped (e.g. total_interactions → calls_today, service_level → sla_today)",
                    "Version history — restore earlier saved dashboard configurations",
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
                "id": "platform-settings",
                "title": "Platform settings",
                "paragraphs": ["Open Platform Settings from the link at the top of any Admin page."],
                "bullets": [
                    "Timezone — controls how dates and times display across dashboards",
                    "Real-Time Service Level Settings — SLA seconds, SLA percent target, and short-abandon threshold for Live Operations",
                    "MFA Enforcement — require MFA for all users in the tenant",
                ],
            },
            {
                "id": "simulation",
                "title": "Simulation engine",
                "paragraphs": [
                    "Admins can run a synthetic traffic simulation to demo or test Live Operations without a live connector feed.",
                ],
                "bullets": [
                    "Configure speed multiplier, abandon rate, AHT, active agents, and outbound mix",
                    "Start, Stop, Restart, Pause, and Resume the simulation",
                    "Inject scenario events: volume spike, SLA breach, agent dropout, high abandon rate, low CSAT",
                    "Paused simulation freezes new interactions while preserving current live state",
                ],
            },
            {
                "id": "roles",
                "title": "Roles and access",
                "table": {
                    "headers": ["Role", "Typical access"],
                    "rows": [
                        ["Admin", "Full configuration, Platform Settings, simulation, and all analytics"],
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
    {
        "id": "help-and-reference",
        "title": "Help and reference",
        "sections": [
            {
                "id": "help-section",
                "title": "Using Help",
                "paragraphs": [
                    "The Help section contains two reference documents, each available in the app and as a downloadable PDF.",
                ],
                "bullets": [
                    "User Guide — this document; product walkthrough, features, and administration",
                    "Metrics Dictionary — full data dictionary for all 85 historical and 27 live metrics with formulas and scope",
                    "Switch between documents using the tabs at the top of any Help page",
                    "Download PDF — each document has its own PDF export button",
                ],
            },
            {
                "id": "metrics-dictionary",
                "title": "Metrics data dictionary",
                "paragraphs": [
                    "The Metrics Dictionary documents every historical and live metric in CCPulse — including metric IDs, formulas, scope, and where each metric appears.",
                    "Open Help → Metrics Dictionary in the application, or download the PDF from that page for an offline reference copy.",
                ],
                "bullets": [
                    "85 historical metrics from the MetricsEngine catalog (date-range analytics)",
                    "27 live metrics for Live Operations (today in the tenant time zone → now)",
                    "Canonical definitions: AHT = talk + hold + wrap; Calls Offered = inbound only; live Service Level capped at 100%",
                    "Three SLA definitions on live UI: Service Level (Live), SLA Today (Historical), and SLA bands",
                    "Dashboard Builder live overlay mappings (historical metric → live KPI key)",
                    "Tenant settings that affect metric calculations",
                ],
            },
            {
                "id": "metric-standards",
                "title": "Key metric standards",
                "paragraphs": [
                    "These standards apply across Report Builder, analytics pages, and Live Operations unless a tile subtitle says otherwise:",
                ],
                "table": {
                    "headers": ["Concept", "Standard definition"],
                    "rows": [
                        ["Completed interaction", "abandoned = false AND ended_at IS NOT NULL"],
                        ["Average Handle Time (AHT)", "AVG(talk + hold + wrap) on completed interactions where sum > 0"],
                        ["Calls Offered", "Inbound interactions only (direction = inbound)"],
                        ["Waiting (live)", "Pre-answer queue wait — not abandoned, not yet answered"],
                        ["Short abandon", "Abandoned with queue time ≤ tenant short_abandon_seconds"],
                        ["True abandon", "Abandoned with queue time > tenant short_abandon_seconds"],
                        ["Historical Service Level", "Per-queue sla_target_seconds; answered calls as denominator"],
                        ["Live Service Level", "Per-queue target, else tenant realtime_sla_seconds; inbound; selected Service Level calculation; max 100%"],
                    ],
                },
            },
        ],
    },
]
