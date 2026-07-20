# CCPulse User Guide

> **In-product help:** Open **Help** in the sidebar (`/dashboard/help`) for the interactive guide with screenshots and a **Download PDF** button.

**CCPulse** (CCaaS Analytics BI) is a contact-centre analytics platform for inbound and outbound operations. It connects to your CCaaS platform, ingests interaction data, and provides historical analytics, custom reports, live operations monitoring, and wallboard displays.

This guide describes how to use the application as an end user. It reflects the current product behaviour in CCPulse.

---

## Table of contents

1. [Getting started](#1-getting-started)
2. [User roles and access](#2-user-roles-and-access)
3. [Navigation and layout](#3-navigation-and-layout)
4. [Global controls (date range and filters)](#4-global-controls-date-range-and-filters)
5. [Executive Overview](#5-executive-overview)
6. [Analytics pages](#6-analytics-pages)
7. [Report Builder](#7-report-builder)
8. [Dashboard Builder and display mode](#8-dashboard-builder-and-display-mode)
9. [Live Operations (real-time)](#9-live-operations-real-time)
10. [Preset dashboards and wallboard](#10-preset-dashboards-and-wallboard)
11. [AI Assistant](#11-ai-assistant)
12. [Administration](#12-administration)
13. [Account settings and security](#13-account-settings-and-security)
14. [Exports and scheduled delivery](#14-exports-and-scheduled-delivery)
15. [Business units and data scoping](#15-business-units-and-data-scoping)
16. [Known limitations](#16-known-limitations)
17. [Quick reference](#17-quick-reference)

---

## 1. Getting started

### Signing in

1. Open the application URL (default local install: `http://localhost:3000`).
2. You are redirected to **Login** (`/login`).
3. Enter your email and password (minimum 8 characters).
4. Click **Sign in**.

**Alternative sign-in methods** (when configured by your administrator):

- **Continue with Google**
- **Continue with Microsoft**

### Multi-factor authentication (MFA)

If MFA is enabled on your account:

1. After entering your password, you are redirected to **MFA Challenge** (`/mfa-challenge`).
2. Enter the 6-digit code from your authenticator app.
3. Click **Verify**.

If your organisation requires MFA and you have not set it up yet, you are redirected to **MFA Setup** (`/mfa-setup`) to scan a QR code and enrol your authenticator app.

### Forgot password

1. On the login page, click **Forgot password?**
2. Enter your email on `/forgot-password`.
3. Check your email for a one-time code.
4. Complete the reset on `/reset-password` with your email, code, and new password.

> Password reset requires email delivery to be configured on the platform.

### First-time setup (administrators)

Before analytics data appears, an administrator must:

1. Go to **Admin → Connectors** and add at least one data connector (Aircall or Amazon Connect).
2. Activate the connector and run a sync.
3. Optionally configure disposition codes, users, business units, and tenant timezone.

Until an active connector exists, users see an **onboarding screen** instead of dashboard content, with a link to configure connectors.

### Signing out

Click **Sign out** at the bottom of the left sidebar.

---

## 2. User roles and access

CCPulse has five roles. Your administrator assigns your role when inviting you.

| Role | Typical use |
|------|-------------|
| **Admin** | Full platform configuration, all analytics, user and connector management |
| **Supervisor** | Team oversight, live ops, reports, dashboards, AI Assistant |
| **Analyst** | Reporting, dashboards, deep-dive analytics, AI Assistant |
| **Viewer** | Read-only analytics; cannot save reports or build dashboards |
| **Agent** | Personal performance view only |

### What each role can do

| Feature | Admin | Supervisor | Analyst | Viewer | Agent |
|---------|:-----:|:----------:|:-------:|:------:|:-----:|
| Executive Overview and analytics pages | ✓ | ✓ | ✓ | ✓ | Limited* |
| Live Operations | ✓ | ✓ | ✓ | ✓ | ✗ |
| Run report previews | ✓ | ✓ | ✓ | ✓ | ✗ |
| Save, schedule, export reports | ✓ | ✓ | ✓ | ✗ | ✗ |
| Dashboard Builder (create/edit) | ✓ | ✓ | ✓ | ✗ | ✗ |
| View saved dashboards | ✓ | ✓ | ✓ | ✓ | ✗ |
| Preset dashboards and Wallboard (sidebar) | ✓ | ✓ | ✓ | ✗ | ✗ |
| AI Assistant | ✓ | ✓ | ✓ | ✗ | ✗ |
| My Performance | ✓† | ✓† | ✓† | ✓† | ✓ |
| Admin section | ✓ | ✗ | ✗ | ✗ | ✗ |

\* **Agent** users see the analytics menu in the sidebar, but most analytics APIs are restricted. Agents should use **My Performance** (`/dashboard/my-performance`), which requires an administrator to link an **Agent ID** to their user account.

† **My Performance** is available to any role when an agent ID is linked to the account.

---

## 3. Navigation and layout

### Left sidebar

The sidebar is the main navigation. Sections can be collapsed; your expand/collapse preference is remembered.

| Section | Contents |
|---------|----------|
| **My Performance** | Shown only for Agent role |
| **Overview** | Executive Overview (home dashboard) |
| **Analytics** | Live Operations, Agents, Queues, Outbound, Dispositions, Customer Experience, Report Builder, Dashboard Builder, AI Assistant |
| **Dashboards** | Full-screen preset dashboards and Wallboard (Admin, Supervisor, Analyst only; opens in new tab) |
| **Admin** | Connectors, Disposition Codes, Users, Business Units, Simulation (Admin only) |

Footer links:

- **Settings** → Account settings (`/dashboard/settings`)
- **Sign out**

### Top bar

On all dashboard and admin pages, the top bar shows:

- **Page title** (set by the current page)
- **Active filter count** (when filters are applied)
- **Date range picker**
- **Filter chips** (Connector, Queue, Agent, Channel)
- **Dark mode** toggle
- **Notifications** bell (placeholder — not yet functional)

### Collapsing the sidebar

Click the chevron on the sidebar edge to collapse it to icons only. Click again to expand.

---

## 4. Global controls (date range and filters)

Most historical analytics pages respect the **global date range** and **global filters** in the top bar.

### Date range

| Preset | Meaning |
|--------|---------|
| **Today** | Current calendar day |
| **Yesterday** | Previous calendar day |
| **7D** | Last 7 days |
| **30D** | Last 30 days |
| **Month** | Current calendar month |
| **Custom** | Pick start and end dates manually |

Default: **Last 7 days**. Your last selected preset is remembered across sessions.

Changing the date range refreshes all metric data on the current page.

### Global filters

Click a filter chip to open a checkbox panel:

| Filter | Description |
|--------|-------------|
| **Connector** | Limit to one or more CCaaS connectors |
| **Queue** | Limit to selected queues |
| **Agent** | Limit to selected agents |
| **Channel** | voice, chat, email, sms |

- Use **Select all** / **Unselect all** within each filter.
- Click **Clear** to remove all active filters.
- Filters are **not** persisted across browser sessions — they reset on reload.

> Report Builder has its own additional filters (including campaigns) that initialise from the global filters but can be changed per report.

---

## 5. Executive Overview

**Path:** `/dashboard`  
**Menu:** Overview

The Executive Overview is your leadership snapshot for the selected date range.

### What you see

- **KPI cards** — Total Interactions, Abandon Rate, Average Handle Time, Service Level, CSAT, FCR, with sparklines and comparison to the prior period
- **Volume trend** — Line chart of interaction volume over time
- **Handle time distribution** — Bar chart of handle-time bands
- **Top agents table** — Click any row to open the **Agent detail drawer**

### Reporting period

The page includes its own reporting-period bar with the same date range picker as the top bar, so you can adjust the period without leaving the overview.

---

## 6. Analytics pages

All analytics pages use the global date range and filters unless noted.

### Agents — `/dashboard/agents`

- Sortable agent leaderboard (volume, AHT, CSAT, FCR, etc.)
- Click an agent to open a detail drawer with tabs:
  - **Overview** — Summary KPIs
  - **Trends** — 30-day AHT and CSAT trends
  - **Interactions** — Recent interaction list
  - **Dispositions** — Disposition breakdown
- Deep link: `?agent_id=<id>` opens a specific agent directly

### Queues — `/dashboard/queues`

- Per-queue KPI cards
- SLA trend lines by queue
- Volume by queue (30-minute or hourly buckets)
- Volume heatmap (day-of-week × hour-of-day)

### Outbound — `/dashboard/outbound`

- Campaign list with status badges (active, paused, completed)
- Summary KPIs: total dials, contact rate, right-party contact rate, conversion, dials/hour, callbacks
- Click a campaign row to open **Campaign detail** (`/dashboard/outbound/[campaign_id]`)

**Campaign detail** includes performance KPIs, disposition breakdown, agent stats, and a **Contacts** tab with CSV export. Administrators can **Import Contacts** on this page.

### Dispositions — `/dashboard/dispositions`

- Donut chart and table of disposition counts
- Prior-period comparison on counts
- Summary quality KPIs (FCR, etc.)

### Customer Experience — `/dashboard/customer-experience`

- CSAT and NPS gauges
- FCR and repeat-contact trends
- CSAT score distribution and NPS promoter/detractor breakdown
- Survey response table
- Low-CSAT and repeat-contact interaction tables

### My Performance — `/dashboard/my-performance`

**For Agent role** (or any user with a linked Agent ID).

- Uses **page-local** date presets (Today, Yesterday, Last 7/30 days) — not the top-bar date range
- Personal KPIs and recent interactions table
- If no agent ID is linked, a message explains that an administrator must configure the link

---

## 7. Report Builder

**Path:** `/dashboard/reports`  
**Roles:** All except Agent can preview; Admin, Supervisor, and Analyst can save, schedule, and export.

Report Builder lets you create custom tabular and chart reports from 80+ contact-centre metrics.

### Step-by-step: building a report

#### 1. Choose a starting point (optional)

**Report Templates** (left sidebar) — 10 built-in templates:

| Template | Purpose |
|----------|---------|
| Daily Operations Summary | Inbound volume, abandonment, ASA, SLA by day |
| Agent Performance Scorecard | Agent handle time, CSAT, transfers |
| Queue SLA Compliance | Queue-level SLA and answer performance |
| Disposition Analysis | Disposition breakdown with FCR context |
| Customer Experience Weekly | CSAT, NPS, FCR, survey response by week |
| Outbound Campaign Performance | Dialler productivity and conversion |
| Team Performance | Team volume, AHT, abandon, SLA |
| Executive Summary | Leadership snapshot across volume, SLA, CX |
| Hourly Intraday Pattern | Intraday trend metrics |
| Channel Mix Report | Volume and quality by channel |

**Quick presets** (above the metric list) — one-click metric sets such as Executive Snapshot, Queue & SLA, Agent Scorecard, Intraday Trends, etc.

**Saved Reports** (left sidebar) — click to load a previously saved report.

#### 2. Select metrics

- Browse metrics by category or use **search**.
- Filter chips: All, KPIs, Rates, Trends, Outbound.
- Each metric shows its unit type (Count, Rate, Time, Trend, Heatmap, etc.).
- Selected metrics appear as removable chips above the list.

**Compatibility rules** — the picker prevents invalid combinations:

| Rule | Example of blocked mix |
|------|------------------------|
| Interval vs period aggregate | Service Level Trend + monthly Service Level |
| Queue-level vs agent-level | Queue Abandonment Rate + Agent Occupancy |
| FCR lookback vs operational | FCR Rate + Average Speed of Answer |
| Inbound vs outbound | Inbound Service Level + Outbound Dropped Call Rate |
| Voice vs digital | Voice Average Talk Time + Chat Concurrency |

Incompatible metrics are greyed out with an explanation. An **Active report context** banner shows which reporting families are in play.

#### 3. Choose Group by

| Option | Use when |
|--------|----------|
| **Summary** | Single-period totals or interval/trend reports |
| **Agent** | Per-agent breakdown (agent-level metrics only) |
| **Queue** | Per-queue breakdown (queue-level metrics only) |
| **Channel** | Per-channel breakdown |
| **Team** | Per-team breakdown |
| **Disposition** | Per-disposition breakdown |
| **Campaign** | Outbound campaign breakdown |
| **Date (daily)** | Daily time series of period KPIs |
| **Week** | Weekly time series |
| **Month** | Monthly time series |
| **Hour of day** | Hour-of-day pattern (period KPIs only) |

Incompatible group-by options are greyed out based on your metric selection.

#### 4. Interval control (trend and heatmap reports)

When you select **trend** or **heatmap** metrics with **Summary** grouping, an **Interval** section appears:

| Interval | Best for |
|----------|----------|
| **30 minutes** | Fine-grained intraday staffing |
| **Hour** | Standard intraday patterns (default) |
| **Day** | Multi-day trend shape |
| **Week** | Long-range weekly patterns |

Heatmap metrics always display as day-of-week × hour-of-day cells.

Trend results render as a **line chart** in the preview and as flattened rows in the table (`Bucket`, metric columns).

#### 5. Compare to previous period

Available only when:

- **Group by** is **Summary**, and
- You have **period aggregate KPIs** selected (not trend/heatmap metrics)

When enabled, the report adds `_previous` and `_change_pct` columns for each KPI, comparing to the immediately preceding period of equal length.

#### 6. Set filters

Report-specific filters (initialised from the top bar):

- Agents, Queues, Channels, Connectors, Campaigns

The report date range always uses the **global date range** from the top bar.

#### 7. Run, save, and export

1. Enter a **report name**.
2. Click **Run Report** — preview table and chart appear below.
3. Click **Save** to persist the report configuration.
4. Export:
   - **CSV** — flat file download
   - **XLSX** — Excel workbook
   - **PDF** — formatted report with chart
   - **Download chart as PNG** — from the chart card header

#### 8. Schedule automated delivery (optional)

In the **Schedule** section:

1. Check **Enable scheduled email delivery**.
2. Choose **Frequency**: Daily, Weekly, or Monthly.
3. Set **Time** (HH:MM in tenant timezone).
4. For weekly: set **Day of week** (0 = Monday).
5. For monthly: set **Day of month** (1–28).
6. Enter **Recipients** (comma-separated email addresses).
7. Choose **Export format** for the attachment.

> Scheduled delivery requires SMTP to be configured on the platform.

---

## 8. Dashboard Builder and display mode

**Path:** `/dashboard/dashboard-builder`  
**Roles:** Admin, Supervisor, Analyst can create and edit; Viewer can view and refresh.

### Building a dashboard

1. Select metrics from the catalog (no compatibility restrictions — pick freely).
2. Set filters: agents, queues, channels, connectors.
3. Enter a **dashboard name**.
4. Click **Save**.
5. Click **Preview refresh** to load current values.
6. Click **Launch** to open full-screen display mode.

### Display mode — `/display/[dashboardId]`

- Full-screen layout optimised for monitors
- Auto-refreshes at the dashboard's interval (default: every 30 seconds)
- Combines REST snapshot data with live WebSocket updates where available
- Dark theme, tenant clock, connection status badge

---

## 9. Live Operations (real-time)

**Path:** `/dashboard/realtime`  
**Roles:** Admin, Supervisor, Analyst, Viewer

Live Operations shows near-real-time contact-centre activity via WebSocket updates.

### Header controls

- **Connection status** — Live, Reconnecting, or Offline
- **Pause** — freeze tile updates
- **Configure** — show/hide and reorder metric tiles

### Metric tiles

16 configurable metrics across five groups:

| Group | Examples |
|-------|----------|
| Volume | Calls Offered, Answered, Active, Queued, All Today |
| Abandonment | True Abandon Rate, True Abandoned, Short Abandoned, Max Abandon Wait |
| Speed and Efficiency | Avg Handle Time, Avg Speed of Answer |
| Service Level | Service Level (real-time) |
| Agents | Enabled, Available, Active, Not Available |

**Configure metrics** panel:

- Show or hide individual tiles
- Drag to reorder (saved per browser)
- Set **threshold alerts** with colour tiers (saved per browser)

### Other panels

- **SLA achievement banner** — progress against tenant SLA targets
- **Agents Right Now** — approximated agent presence table
- **Inbound Right Now** — per-queue status cards (waiting, longest wait, SLA, agents on call)
- **Live call activity** — recent interaction feed
- **Team/queue stacked chart** — volume by team and queue
- **Hourly volume** — today's volume by hour
- **Hours breakdown** — business hours vs outside hours vs weekend

### SLA settings (administrators)

Administrators can adjust real-time SLA targets inline via the SLA settings modal, or at **Admin → Platform Settings**:

- SLA % target
- SLA answer-time threshold (seconds)
- Short-abandon threshold (seconds)

> Agent presence is approximated from recent interaction data unless your live CCaaS connector provides true agent-state events. A tooltip on the Agents panel notes this limitation.

---

## 10. Preset dashboards and wallboard

Preset dashboards open in a **new browser tab** as full-screen displays. They are listed under **Dashboards** in the sidebar (Admin, Supervisor, Analyst only).

| Dashboard | Path | Focus |
|-----------|------|-------|
| Queue Health Monitor | `/dashboards/queue-health` | Waiting calls, abandon rate, per-queue health |
| Agent State Board | `/dashboards/agent-state` | Agent cards by state; team filter |
| Service Level | `/dashboards/service-level` | SLA gauge, met/breached, hourly SLA trend |
| Team Leaderboard | `/dashboards/leaderboard` | Agent rankings by CSAT, volume, FCR, AHT |
| Volume and Capacity | `/dashboards/volume-capacity` | Load ratio, capacity advice, hourly volume |
| Campaign Dialler | `/dashboards/campaign-dialler` | Outbound campaign KPIs and dispositions |
| Outbound Performance | `/dashboards/outbound-performance` | Active campaign metrics and agent rankings |

### Wallboard — `/wallboard`

Designed for large monitors and TV displays:

- KPI strip: Calls Today, Active Now, Abandon Rate, AHT, SLA Today, Agents Available
- Queue grid with waiting count, longest wait, SLA, agents on call
- Recent interactions ticker (last 10)
- Tenant clock (tenant timezone)

---

## 11. AI Assistant

**Path:** `/dashboard/ai-query`  
**Roles:** Admin, Supervisor, Analyst

Ask natural-language questions about your contact-centre data.

### How to use

1. Type a question in the input bar, or click a **starter suggestion**:
   - Busiest hour yesterday
   - Worst SLA queue this week
   - Top agents by CSAT
   - Abandon rate comparison
   - AHT trend
2. Review the response.
3. Use **Copy** to copy the answer to your clipboard.
4. Rate the response with **thumbs up** or **thumbs down**.

Queries are logged on the backend for quality review.

---

## 12. Administration

**Roles:** Admin only  
**Path prefix:** `/admin/`

### Connectors — `/admin/connectors`

Connect CCPulse to your CCaaS platform.

**Supported platforms:** Aircall, Amazon Connect

1. Click **Add connector**.
2. Enter a display name and API credentials.
3. Click **Test & Save**.
4. Note the **Webhook URL** shown — configure it in your CCaaS platform if required.
5. Click **Sync** to pull historical data.

Connector status badges: Active, Error, Inactive.

### Disposition Codes — `/admin/dispositions`

Manage how interaction outcomes are categorised.

- Add, edit, and deactivate disposition codes
- Set name, category, and display order
- **Import CSV** or download a template

### Users — `/admin/users`

- **Invite users** with email and role (Admin, Supervisor, Analyst, Viewer)
- Change roles inline
- **Edit** a user to set role and link an **Agent ID** (required for My Performance)
- **Assign Business Units** — controls which data a restricted user can see

### Business Units — `/admin/business-units`

Create a hierarchical organisational structure.

- Add root or child business units
- Edit name, description, and parent
- Deactivate units no longer in use
- Assign BUs to users, agents, and queues (from Users page or connector context)

Parent BU access automatically includes all active child BUs.

### Simulation — `/admin/simulation`

Generate synthetic interaction data for testing and demos.

- Start/stop the generator
- Configure speed multiplier, abandon rate, AHT, agent count, outbound rate
- Inject scenario events: volume spike, SLA breach, agent dropout, high abandon, low CSAT

### Platform Settings — `/admin/settings`

| Setting | Effect |
|---------|--------|
| **Timezone** | All clocks and date displays across the platform |
| **Real-time SLA** | SLA %, answer-time threshold, short-abandon seconds |
| **Require MFA** | Forces all users to enrol MFA on next login |

---

## 13. Account settings and security

**Path:** `/dashboard/settings`  
**Available to:** All roles

### MFA management

- **Enable MFA** — scan QR code with authenticator app
- **Disable MFA** — requires current password and a valid TOTP code

### Session behaviour

- Access tokens expire after **15 minutes**; the application refreshes automatically using your stored refresh token.
- If refresh fails, you are redirected to login with a session-expired message.

---

## 14. Exports and scheduled delivery

| Location | Formats | Who can export |
|----------|---------|----------------|
| Report Builder | CSV, XLSX, PDF | Admin, Supervisor, Analyst |
| Report chart preview | PNG | Admin, Supervisor, Analyst |
| Data tables (various pages) | CSV | Where export button is shown |
| Scheduled reports | CSV, XLSX, PDF (email) | Admin, Supervisor, Analyst |

To export a report:

1. Build and **Run** the report (or load a saved report).
2. Click **CSV**, **XLSX**, or **PDF**.
3. The file downloads to your browser.

---

## 15. Business units and data scoping

CCPulse supports **business unit (BU) scoping** for multi-site or multi-department organisations. This is **not** a filter you select in the analytics UI — it is applied automatically based on your account.

### How it works

| User type | Data visibility |
|-----------|-----------------|
| **Admin** | All tenant data |
| **User with no BUs assigned** | All tenant data |
| **User with BUs assigned** | Only agents, queues, and interactions in those BUs (plus child BUs) |

### What this means in practice

- Agent and queue dropdown filters only show agents/queues in your scope.
- Historical metrics, reports, and dashboards respect your BU assignment silently.
- **Real-time (Live Operations) does not yet apply BU scoping** — restricted users may see tenant-wide live data even if historical views are scoped.

### Setting up BUs (administrators)

1. Create business units at **Admin → Business Units**.
2. Assign BUs to agents and queues (via connector or admin pages).
3. Assign BUs to users at **Admin → Users → Business Units**.

---

## 16. Known limitations

| Area | Limitation |
|------|------------|
| **Connectors** | Only Aircall and Amazon Connect are implemented |
| **BU filter** | No user-facing BU picker; scoping is assignment-based only |
| **Real-time BU scoping** | Live Operations shows tenant-wide data |
| **Agent role** | Most analytics pages are inaccessible; use My Performance |
| **Viewer role** | Cannot save reports, export, build dashboards, or use AI |
| **Notifications** | Top-bar bell is not yet functional |
| **Report scheduling** | Requires SMTP configuration |
| **Password reset** | Requires email delivery configuration |
| **OAuth** | Requires Google/Microsoft environment configuration |
| **Agent presence** | Approximated from interactions unless live connector provides true state |
| **Compare previous period** | Not available for interval/trend reports |
| **Dashboard Builder** | No metric compatibility rules (unlike Report Builder) |

---

## 17. Quick reference

### URLs

```
Authentication
  /login
  /forgot-password
  /reset-password
  /mfa-challenge
  /mfa-setup
  /oauth-callback

Analytics
  /dashboard                      Executive Overview
  /dashboard/my-performance       Agent self-service
  /dashboard/realtime             Live Operations
  /dashboard/agents
  /dashboard/queues
  /dashboard/outbound
  /dashboard/outbound/[id]        Campaign detail
  /dashboard/dispositions
  /dashboard/customer-experience
  /dashboard/reports              Report Builder
  /dashboard/dashboard-builder
  /dashboard/ai-query             AI Assistant
  /dashboard/settings             Account settings

Preset dashboards (new tab)
  /dashboards/queue-health
  /dashboards/agent-state
  /dashboards/service-level
  /dashboards/leaderboard
  /dashboards/volume-capacity
  /dashboards/campaign-dialler
  /dashboards/outbound-performance

Display
  /wallboard
  /display/[dashboardId]

Administration
  /admin/connectors
  /admin/dispositions
  /admin/users
  /admin/business-units
  /admin/simulation
  /admin/settings
```

### Report Builder compatibility families

When building reports, metrics belong to reporting families. These pairs cannot be combined:

1. **Interval-based** ↔ **Period aggregate**
2. **Queue-level** ↔ **Agent-level**
3. **FCR / lookback** ↔ **Real-time operational**
4. **Inbound** ↔ **Outbound**
5. **Voice durations** ↔ **Digital channel**

### Getting help

- **No data showing?** Check that an active connector exists and has synced data (Admin → Connectors).
- **Cannot save a report?** Confirm your role is Admin, Supervisor, or Analyst.
- **Agent cannot see analytics?** Use My Performance; ensure an Agent ID is linked in Admin → Users.
- **Incompatible metrics greyed out?** Choose metrics from a single compatible family, or use a template designed for that report type.

---

*Document version: 1.0 — reflects CCPulse application state as of July 2026.*
