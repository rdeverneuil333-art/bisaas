export type HelpGuideImage = {
  src: string;
  alt: string;
  caption?: string;
};

export type HelpGuideSection = {
  id: string;
  title: string;
  summary?: string;
  paragraphs?: string[];
  bullets?: string[];
  table?: { headers: string[]; rows: string[][] };
  image?: HelpGuideImage;
  images?: HelpGuideImage[];
};

export type HelpGuideChapter = {
  id: string;
  title: string;
  sections: HelpGuideSection[];
};

export const HELP_GUIDE_META = {
  title: "CCPulse User Guide",
  subtitle: "Contact centre analytics — reports, live operations, and administration",
  version: "1.0",
  updated: "July 2026",
};

export const HELP_GUIDE_CHAPTERS: HelpGuideChapter[] = [
  {
    id: "getting-started",
    title: "Getting started",
    sections: [
      {
        id: "sign-in",
        title: "Signing in",
        paragraphs: [
          "Open CCPulse in your browser and sign in with your email and password. Your organisation may also offer Google or Microsoft single sign-on.",
          "If multi-factor authentication (MFA) is enabled, enter the 6-digit code from your authenticator app after your password.",
        ],
        image: { src: "/help/images/login.png", alt: "CCPulse login screen", caption: "Sign-in screen" },
        bullets: [
          "Minimum password length: 8 characters",
          "Forgot password? Use the link on the login page to reset via email",
          "First-time MFA setup is guided with a QR code scan",
        ],
      },
      {
        id: "navigation",
        title: "Navigation",
        paragraphs: [
          "The left sidebar is your main navigation. Sections can be collapsed; your preference is remembered between sessions.",
        ],
        image: { src: "/help/images/sidebar.png", alt: "CCPulse sidebar navigation", caption: "Sidebar — Overview, Analytics, Dashboards, and Admin" },
        bullets: [
          "Overview — Executive leadership snapshot",
          "Analytics — Live ops, agents, queues, reports, AI Assistant, and more",
          "Dashboards — Full-screen preset displays (supervisor roles)",
          "Admin — Connectors, users, business units (administrators only)",
        ],
      },
      {
        id: "global-controls",
        title: "Date range and filters",
        paragraphs: [
          "Most historical pages use the top bar to control the reporting period and scope of data.",
        ],
        image: { src: "/help/images/topbar-filters.png", alt: "Top bar with date range and filters", caption: "Date range picker and global filters" },
        bullets: [
          "Date presets: Today, Yesterday, 7D, 30D, Month, or Custom",
          "Filters: Connector, Queue, Agent, Channel (multi-select)",
          "Use Select all / Unselect all within each filter panel",
          "Changing the date range refreshes metrics on the current page",
        ],
      },
    ],
  },
  {
    id: "analytics",
    title: "Analytics pages",
    sections: [
      {
        id: "overview",
        title: "Executive Overview",
        paragraphs: [
          "The home dashboard provides a leadership snapshot: volume, abandonment, handle time, service level, CSAT, and FCR with prior-period comparison.",
        ],
        image: { src: "/help/images/overview.png", alt: "Executive Overview dashboard", caption: "Executive Overview — KPI cards, trends, and top agents" },
        bullets: [
          "KPI cards include sparklines and change vs. previous period",
          "Click any agent in the top agents table to open the detail drawer",
        ],
      },
      {
        id: "agents-queues",
        title: "Agents, Queues, and Outbound",
        bullets: [
          "Agents — Leaderboard with sortable columns; agent detail drawer with trends and interactions",
          "Queues — Per-queue KPIs, SLA trends, volume charts, and heatmaps",
          "Outbound — Campaign list and drill-down performance with contact import (admin)",
          "Dispositions — Outcome breakdown with donut chart and period comparison",
          "Customer Experience — CSAT, NPS, FCR, repeat-contact analysis",
        ],
        image: { src: "/help/images/agents.png", alt: "Agents analytics page", caption: "Agents page — leaderboard and performance metrics" },
      },
    ],
  },
  {
    id: "report-builder",
    title: "Report Builder",
    sections: [
      {
        id: "building-reports",
        title: "Building a custom report",
        paragraphs: [
          "Report Builder lets you combine 80+ contact-centre metrics, choose how to group data, and preview charts and tables before saving or exporting.",
        ],
        image: { src: "/help/images/report-builder.png", alt: "Report Builder page", caption: "Report Builder — metrics, group by, interval, and preview" },
        bullets: [
          "Start from a template, quick preset, or saved report",
          "Select metrics by category or search; incompatible metrics are blocked automatically",
          "Group by: Summary, Agent, Queue, Channel, Team, Date, Week, Month, and more",
          "Interval control (30 min / Hour / Day / Week) appears for trend and heatmap metrics",
          "Run, Save, and Export as CSV, XLSX, or PDF",
        ],
      },
      {
        id: "compatibility",
        title: "Metric compatibility rules",
        paragraphs: [
          "To prevent mathematically incorrect reports, CCPulse blocks incompatible metric combinations:",
        ],
        table: {
          headers: ["Conflict", "Example"],
          rows: [
            ["Interval vs period aggregate", "SLA Trend + monthly Service Level"],
            ["Queue-level vs agent-level", "Queue Abandonment + Agent Occupancy"],
            ["FCR lookback vs operational", "FCR Rate + Average Speed of Answer"],
            ["Inbound vs outbound", "Inbound SLA + Outbound Dial Rate"],
            ["Voice vs digital", "Voice Talk Time + Chat Volume"],
          ],
        },
      },
      {
        id: "compare-previous",
        title: "Compare to previous period",
        paragraphs: [
          "When Group by is Summary and you have period aggregate KPIs (not trends), enable Compare to previous period to add _previous and _change_pct columns for each metric.",
          "This option is disabled for interval/trend reports because bucketed time-series data uses a different comparison model.",
        ],
      },
    ],
  },
  {
    id: "live-ops",
    title: "Live Operations",
    sections: [
      {
        id: "realtime",
        title: "Real-time monitoring",
        paragraphs: [
          "Live Operations shows near-real-time KPIs, queue status, agent presence, and activity feeds via WebSocket updates.",
        ],
        image: { src: "/help/images/live-operations.png", alt: "Live Operations dashboard", caption: "Live Operations — configurable metric tiles and queue status" },
        bullets: [
          "Configure which metric tiles to show and drag to reorder",
          "Set threshold alerts with colour tiers per metric",
          "SLA achievement banner tracks progress against tenant targets",
          "Agent presence is approximated from recent interactions unless a live connector provides true state",
        ],
      },
    ],
  },
  {
    id: "dashboards",
    title: "Dashboards and wallboard",
    sections: [
      {
        id: "preset-dashboards",
        title: "Preset dashboards",
        bullets: [
          "Queue Health Monitor, Agent State Board, Service Level, Team Leaderboard",
          "Volume and Capacity, Campaign Dialler, Outbound Performance",
          "Open in a new tab as full-screen displays for supervisor roles",
        ],
      },
      {
        id: "dashboard-builder",
        title: "Dashboard Builder",
        bullets: [
          "Create custom metric dashboards with filters",
          "Launch full-screen display mode with auto-refresh (default 30 seconds)",
          "Viewers can refresh; analysts and above can create and edit",
        ],
      },
      {
        id: "wallboard",
        title: "Wallboard",
        paragraphs: [
          "The wallboard (/wallboard) is optimised for large monitors: KPI strip, queue grid, and recent interactions ticker with tenant clock.",
        ],
      },
    ],
  },
  {
    id: "admin",
    title: "Administration",
    sections: [
      {
        id: "connectors",
        title: "Connectors and data",
        paragraphs: [
          "Administrators connect CCPulse to Aircall or Amazon Connect. At least one active connector is required before analytics data appears.",
        ],
        image: { src: "/help/images/admin-connectors.png", alt: "Admin connectors page", caption: "Admin — Connectors configuration" },
        bullets: [
          "Add connector, test credentials, sync historical data",
          "Configure webhook URL in your CCaaS platform",
          "Manage disposition codes, users, and business units",
        ],
      },
      {
        id: "roles",
        title: "Roles and access",
        table: {
          headers: ["Role", "Typical access"],
          rows: [
            ["Admin", "Full configuration and all analytics"],
            ["Supervisor", "Live ops, reports, dashboards, AI Assistant"],
            ["Analyst", "Reports, dashboards, deep-dive analytics"],
            ["Viewer", "Read-only analytics; cannot save or export reports"],
            ["Agent", "My Performance only (requires linked Agent ID)"],
          ],
        },
      },
      {
        id: "business-units",
        title: "Business units",
        paragraphs: [
          "Business units scope which data restricted users can see. This is applied automatically — there is no Business Unit filter in the top bar.",
          "Admins and users with no BU assignment see all tenant data. Real-time views do not yet apply BU scoping.",
        ],
      },
    ],
  },
];

export const HELP_GUIDE_TOC = HELP_GUIDE_CHAPTERS.flatMap((chapter) => [
  { id: chapter.id, label: chapter.title, level: 1 as const },
  ...chapter.sections.map((section) => ({
    id: section.id,
    label: section.title,
    level: 2 as const,
    chapterId: chapter.id,
  })),
]);
