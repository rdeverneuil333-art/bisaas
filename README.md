# CCaaS Analytics BI

Multi-tenant contact centre analytics platform with real-time dashboards, custom reporting, and CCaaS connector integrations.

## Prerequisites

- Python 3.11
- Node 20
- Docker
- Docker Compose

## Quick start (Docker, local use only)

Needs only Git and Docker Desktop (or Docker Engine with Compose v2).

```bash
git clone -b cursor/config-version-control https://github.com/rdeverneuil333-art/bisaas.git
cd bisaas

# 1. Create .env with generated JWT keys and encryption key (run once)
docker run --rm -v "${PWD}:/w" -w /w python:3.11-slim sh -c "pip install -q cryptography && python scripts/init_env.py"

# 2. Build and start (first build takes several minutes)
docker compose up -d --build

# 3. Load demo data (run once, after the backend is up)
docker compose exec backend python backend/seed.py
```

Open http://localhost:3000 and sign in as `admin@ccpulse.io` with password `CCPulse123!`.
Other demo users (`super@`, `analyst@`, `viewer@ccpulse.io` and agent users) use the same password; the seed prints the full list.

- Run step 1 before step 2. If compose starts without a `.env` file, Docker creates an empty `.env` folder; delete it and run step 1.
- Stop: `docker compose down`. Reset all data: `docker compose down -v`, then repeat steps 2 and 3.
- AI query, OAuth sign-in, email (password reset, invites, scheduled reports) and live Aircall / Amazon Connect sync need their own credentials in `.env`. Everything else works without them.

## Manual setup

1. Copy `.env.example` to `.env` and populate the required values (`JWT_PRIVATE_KEY`, `JWT_PUBLIC_KEY`, `ENCRYPTION_KEY`), or run `scripts/init_env.py`.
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
