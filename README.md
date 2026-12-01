# CCaaS Analytics BI

Multi-tenant contact centre analytics platform with real-time dashboards, custom reporting, and CCaaS connector integrations.

## Prerequisites

- Python 3.11
- Node 20
- Docker
- Docker Compose

## Local development setup

1. Copy `.env.example` to `.env` and populate all values.
2. Start services: `docker compose up -d --build`. The backend container applies database migrations on startup.
3. To run migrations outside Docker instead, point `DATABASE_URL` at `localhost` and run `cd backend && alembic upgrade head`.
4. Backend API: http://localhost:8000
5. Frontend: http://localhost:3000
6. API docs: http://localhost:8000/docs

## Running tests

```bash
cd backend && pytest
```

## Environment variables

See `.env.example` for the full list of required and optional configuration values.

## Architecture

- **Backend:** FastAPI
- **Frontend:** Next.js 14
- **Database:** PostgreSQL 15
- **Cache / pub-sub:** Redis 7
- **Real-time layer:** WebSocket live snapshot and KPI updates

## Implemented features

- Multi-tenant authentication with JWT (RS256), role-based access control, and business-unit scoping
- OAuth sign-in (Google and Microsoft) and password reset via email OTP
- TOTP multi-factor authentication (per-user setup and tenant-level MFA policy)
- Per-tenant timezone configuration applied across dashboards and live views
- CCaaS connectors: Aircall (webhooks, sync, disposition tags) and Amazon Connect (webhooks, historical backfill via search_contacts)
- Normalised interactions schema with paginated interaction search and detail API
- Metrics engine with pre-built KPIs (volume, abandon rate, AHT, service level, throughput, and more)
- Real-time dashboard and wallboard via WebSocket (live KPIs, queue status, interaction feed, agents available)
- Agent performance dashboard for logged-in agents
- Queue and agent analytics pages
- Customer experience metrics (CSAT, NPS, FCR)
- Disposition analytics and admin disposition CRUD
- Outbound campaign analytics with campaign detail views
- Custom saved reports with CSV, XLSX, and PDF export
- Scheduled report delivery worker (cron-based, email attachment)
- AI natural-language query endpoint with query logging
- Admin: user management, connector configuration, business units, platform settings
- Rate limiting, security headers, health/readiness endpoints

## Known gaps

- Five9, Zendesk, Freshdesk, and Dialpad connectors not built
- Report scheduling requires SMTP configuration
- OAuth requires Google/Microsoft environment variables
