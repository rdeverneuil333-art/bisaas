"""
Standalone database seed script for CCPulse demo data.
Safe to re-run: all inserts use ON CONFLICT DO NOTHING.
"""

from __future__ import annotations

import json
import random
import uuid
from datetime import date, datetime, timedelta, timezone
from typing import Any

from argon2 import PasswordHasher
from sqlalchemy import create_engine, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings
from app.db.models import (
    Agent,
    Base,
    BusinessUnit,
    Campaign,
    CampaignContact,
    Connector,
    Disposition,
    Interaction,
    Queue,
    Tenant,
    User,
)
from app.services.crypto.fernet import encrypt_json

# ---------------------------------------------------------------------------
# Fixed IDs
# ---------------------------------------------------------------------------
TENANT_ID = uuid.UUID("00000000-0000-0000-0000-000000000001")
CONNECTOR_ID = uuid.UUID("00000000-0000-0000-0000-000000000002")
CAMPAIGN_ID = uuid.UUID("00000000-0000-0000-0000-000000000003")
BU_NATIONAL_ID = uuid.UUID("00000000-0000-0000-0001-000000000001")
BU_JHB_ID = uuid.UUID("00000000-0000-0000-0001-000000000002")
BU_CAPE_ID = uuid.UUID("00000000-0000-0000-0001-000000000003")
USER_ADMIN_ID = uuid.UUID("00000000-0000-0000-0002-000000000001")
USER_SUP_ID = uuid.UUID("00000000-0000-0000-0002-000000000002")
USER_ANALYST_ID = uuid.UUID("00000000-0000-0000-0002-000000000003")
USER_VIEWER_ID = uuid.UUID("00000000-0000-0000-0002-000000000004")

AGENTS_DATA = [
    ("agent-001", "Sarah Johnson", "Inbound Sales", BU_JHB_ID),
    ("agent-002", "Michael Peters", "Inbound Sales", BU_JHB_ID),
    ("agent-003", "Fatima Nkosi", "Technical Support", BU_JHB_ID),
    ("agent-004", "James Olivier", "Technical Support", BU_JHB_ID),
    ("agent-005", "Priya Patel", "Collections", BU_CAPE_ID),
    ("agent-006", "David Mokoena", "Collections", BU_CAPE_ID),
    ("agent-007", "Zanele Dlamini", "Retentions", BU_CAPE_ID),
    ("agent-008", "Luca Ferreira", "Retentions", BU_CAPE_ID),
]

_EXTRA_AGENT_NAMES = [
    ("Aisha", "Mbeki"), ("Thabo", "Ndlovu"), ("Nomsa", "Khumalo"), ("Sipho", "Dlamini"),
    ("Lerato", "Molefe"), ("Kagiso", "Mahlangu"), ("Amanda", "Botha"), ("Chris", "Van Wyk"),
    ("Naledi", "Sithole"), ("Johan", "Pretorius"), ("Zinhle", "Gumede"), ("Ryan", "Govender"),
    ("Tshepo", "Mokoena"), ("Hannah", "Jacobs"), ("Mandla", "Zulu"), ("Emma", "Smith"),
    ("Bongani", "Nkosi"), ("Chloe", "Williams"), ("Sibusiso", "Mthembu"), ("Daniel", "Brown"),
    ("Ayanda", "Cele"), ("Matthew", "Jones"), ("Nokuthula", "Maseko"), ("Ethan", "Miller"),
    ("Portia", "Mabaso"), ("Noah", "Davis"), ("Refilwe", "Modise"), ("Liam", "Wilson"),
    ("Karabo", "Motaung"), ("Olivia", "Taylor"), ("Musa", "Shabalala"), ("Sophia", "Anderson"),
    ("Palesa", "Mahlatsi"), ("Jack", "Thomas"), ("Dineo", "Radebe"), ("Ben", "Moore"),
    ("Thandi", "Mnguni"), ("Luke", "Martin"), ("Gugu", "Buthelezi"), ("Adam", "Clark"),
    ("Nompumelelo", "Zwane"), ("Henry", "Lewis"), ("Sello", "Moleko"), ("Grace", "Walker"),
]

_TEAM_ROTATION = [
    ("Inbound Sales", BU_JHB_ID),
    ("Inbound Sales", BU_JHB_ID),
    ("Technical Support", BU_JHB_ID),
    ("Technical Support", BU_JHB_ID),
    ("Collections", BU_CAPE_ID),
    ("Collections", BU_CAPE_ID),
    ("Retentions", BU_CAPE_ID),
    ("Retentions", BU_CAPE_ID),
]

for i, (first, last) in enumerate(_EXTRA_AGENT_NAMES, start=9):
    team, bu_id = _TEAM_ROTATION[(i - 9) % len(_TEAM_ROTATION)]
    AGENTS_DATA.append((f"agent-{i:03d}", f"{first} {last}", team, bu_id))

QUEUES_DATA = [
    ("queue-001", "Inbound Sales", "voice", BU_JHB_ID, 20),
    ("queue-002", "Technical Support", "voice", BU_JHB_ID, 30),
    ("queue-003", "Collections", "voice", BU_CAPE_ID, 25),
    ("queue-004", "Retentions", "voice", BU_CAPE_ID, 20),
    ("queue-005", "Email Support", "email", BU_NATIONAL_ID, 300),
]

TEAM_QUEUE_MAP = {
    "Inbound Sales": ("queue-001", "Inbound Sales"),
    "Technical Support": ("queue-002", "Technical Support"),
    "Collections": ("queue-003", "Collections"),
    "Retentions": ("queue-004", "Retentions"),
}

DISPOSITIONS_DATA = [
    (uuid.UUID("00000000-0000-0000-0004-000000000001"), "disp-001", "Resolved", "service", 0),
    (uuid.UUID("00000000-0000-0000-0004-000000000002"), "disp-002", "Callback", "callback", 1),
    (uuid.UUID("00000000-0000-0000-0004-000000000003"), "disp-003", "Escalated", "service", 2),
    (uuid.UUID("00000000-0000-0000-0004-000000000004"), "disp-004", "Sale", "conversion", 3),
    (uuid.UUID("00000000-0000-0000-0004-000000000005"), "disp-005", "No Answer", "no_contact", 4),
    (uuid.UUID("00000000-0000-0000-0004-000000000006"), "disp-006", "Voicemail", "no_contact", 5),
    (uuid.UUID("00000000-0000-0000-0004-000000000007"), "disp-007", "Do Not Call", "dnc", 6),
    (uuid.UUID("00000000-0000-0000-0004-000000000008"), "disp-008", "Wrong Number", "no_contact", 7),
]

DISPOSITION_BY_EXT = {ext: (disp_id, name) for disp_id, ext, name, _cat, _ord in DISPOSITIONS_DATA}

TEAM_DISPOSITION_WEIGHTS: dict[str, list[tuple[str, int]]] = {
    "Inbound Sales": [
        ("disp-001", 4),
        ("disp-002", 2),
        ("disp-004", 3),
        ("disp-003", 1),
    ],
    "Technical Support": [
        ("disp-001", 5),
        ("disp-002", 2),
        ("disp-003", 2),
        ("disp-008", 1),
    ],
    "Collections": [
        ("disp-001", 3),
        ("disp-002", 3),
        ("disp-005", 2),
        ("disp-007", 1),
        ("disp-006", 1),
    ],
    "Retentions": [
        ("disp-001", 3),
        ("disp-002", 2),
        ("disp-004", 2),
        ("disp-003", 2),
        ("disp-005", 1),
    ],
}

FIRST_NAMES = ["Thabo", "Nomsa", "Johan", "Aisha", "Pieter", "Lerato", "Sipho", "Emma", "Kabelo", "Zinhle"]
LAST_NAMES = ["Mbeki", "Van Wyk", "Ndlovu", "Pillay", "Botha", "Khumalo", "Govender", "Sithole", "Jacobs", "Molefe"]
CONTACT_STATUSES = ["pending"] * 60 + ["contacted"] * 25 + ["dnc"] * 10 + ["exhausted"] * 5


def _sync_database_url() -> str:
    settings = get_settings()
    # asyncpg is async-only; use psycopg (v3, in requirements.txt) for sync SQLAlchemy.
    url = settings.DATABASE_URL.replace("+asyncpg", "")
    if url.startswith("postgresql://"):
        url = url.replace("postgresql://", "postgresql+psycopg://", 1)
    return url


def _prepare_database(engine) -> None:
    """Ensure tables/columns match current models (handles partial migrations)."""
    with engine.begin() as conn:
        conn.execute(
            text(
                """
                DO $$ BEGIN
                  ALTER TABLE users ALTER COLUMN agent_id TYPE VARCHAR USING agent_id::text;
                EXCEPTION WHEN others THEN NULL;
                END $$;
                """
            )
        )
        conn.execute(text("ALTER TABLE users DROP CONSTRAINT IF EXISTS users_role_check"))
        conn.execute(
            text(
                """
                ALTER TABLE users ADD CONSTRAINT users_role_check
                CHECK (role IN ('admin', 'supervisor', 'analyst', 'viewer', 'agent'))
                """
            )
        )
        for ddl in (
            "ALTER TABLE interactions ADD COLUMN IF NOT EXISTS disposition_id UUID",
            "ALTER TABLE interactions ADD COLUMN IF NOT EXISTS disposition_name VARCHAR",
            "ALTER TABLE interactions ADD COLUMN IF NOT EXISTS campaign_id UUID",
            "ALTER TABLE interactions ADD COLUMN IF NOT EXISTS is_outbound_campaign BOOLEAN NOT NULL DEFAULT FALSE",
            "ALTER TABLE interactions ADD COLUMN IF NOT EXISTS dial_attempt_number INTEGER",
            "ALTER TABLE interactions ADD COLUMN IF NOT EXISTS right_party_contact BOOLEAN",
        ):
            conn.execute(text(ddl))

    Base.metadata.create_all(bind=engine, checkfirst=True)


def _insert_ignore(session: Session, table: Any, rows: list[dict[str, Any]], conflict_cols: list[str]) -> int:
    if not rows:
        return 0
    stmt = insert(table).values(rows)
    stmt = stmt.on_conflict_do_nothing(index_elements=conflict_cols)
    result = session.execute(stmt)
    session.commit()
    return result.rowcount or 0


def seed_tenant(session: Session) -> None:
    rows = [
        {
            "tenant_id": TENANT_ID,
            "name": "CCPulse Demo Contact Centre",
            "slug": "demo",
            "plan_tier": "pro",
            "timezone": "Africa/Johannesburg",
            "is_active": True,
            "mfa_required": False,
            "settings": {},
        }
    ]
    _insert_ignore(session, Tenant, rows, ["tenant_id"])


def seed_business_units(session: Session) -> None:
    rows = [
        {
            "bu_id": BU_NATIONAL_ID,
            "tenant_id": TENANT_ID,
            "name": "National Operations",
            "parent_bu_id": None,
            "is_active": True,
        },
        {
            "bu_id": BU_JHB_ID,
            "tenant_id": TENANT_ID,
            "name": "Johannesburg",
            "parent_bu_id": BU_NATIONAL_ID,
            "is_active": True,
        },
        {
            "bu_id": BU_CAPE_ID,
            "tenant_id": TENANT_ID,
            "name": "Cape Town",
            "parent_bu_id": BU_NATIONAL_ID,
            "is_active": True,
        },
    ]
    _insert_ignore(session, BusinessUnit, rows, ["bu_id"])


def seed_connector(session: Session) -> None:
    encrypted = encrypt_json({"api_id": "demo", "api_key": "demo"})
    rows = [
        {
            "connector_id": CONNECTOR_ID,
            "tenant_id": TENANT_ID,
            "platform": "aircall",
            "display_name": "Demo Aircall",
            "credentials": {"encrypted": encrypted},
            "is_active": True,
            "sync_status": "synced",
            "settings": {},
        }
    ]
    _insert_ignore(session, Connector, rows, ["connector_id"])


def _resolve_demo_seed_password() -> tuple[str, str]:
    settings = get_settings()
    password = settings.resolve_demo_seed_password()
    return password, PasswordHasher().hash(password)


def seed_users(session: Session, demo_password: str, hashed_password: str) -> list[dict[str, str]]:
    login_rows: list[dict[str, str]] = []

    staff_users = [
        (USER_ADMIN_ID, "admin@ccpulse.io", "Admin User", "admin"),
        (USER_SUP_ID, "super@ccpulse.io", "Sam Supervisor", "supervisor"),
        (USER_ANALYST_ID, "analyst@ccpulse.io", "Ana Analyst", "analyst"),
        (USER_VIEWER_ID, "viewer@ccpulse.io", "Vera Viewer", "viewer"),
    ]
    rows: list[dict[str, Any]] = []
    for user_id, email, full_name, role in staff_users:
        rows.append(
            {
                "user_id": user_id,
                "tenant_id": TENANT_ID,
                "email": email,
                "hashed_password": hashed_password,
                "full_name": full_name,
                "role": role,
                "agent_id": None,
                "bu_ids": [],
                "is_active": True,
            }
        )
        login_rows.append({"email": email, "password": demo_password, "role": role})

    for i, (ext_id, name, _team, _bu) in enumerate(AGENTS_DATA, start=1):
        first, last = name.split(" ", 1)
        email = f"{first.lower()}.{last.lower()}@ccpulse.io"
        user_id = uuid.UUID(f"00000000-0000-0000-0003-{str(i).zfill(12)}")
        rows.append(
            {
                "user_id": user_id,
                "tenant_id": TENANT_ID,
                "email": email,
                "hashed_password": hashed_password,
                "full_name": name,
                "role": "agent",
                "agent_id": ext_id,
                "bu_ids": [],
                "is_active": True,
            }
        )
        login_rows.append({"email": email, "password": demo_password, "role": "agent"})

    _insert_ignore(session, User, rows, ["email"])
    return login_rows


def seed_dispositions(session: Session) -> None:
    rows = [
        {
            "disposition_id": disp_id,
            "tenant_id": TENANT_ID,
            "connector_id": CONNECTOR_ID,
            "external_id": ext_id,
            "name": name,
            "category": category,
            "display_order": order,
            "is_active": True,
        }
        for disp_id, ext_id, name, category, order in DISPOSITIONS_DATA
    ]
    _insert_ignore(session, Disposition, rows, ["disposition_id"])


def seed_campaign(session: Session) -> None:
    today = date.today()
    rows = [
        {
            "campaign_id": CAMPAIGN_ID,
            "tenant_id": TENANT_ID,
            "connector_id": CONNECTOR_ID,
            "name": "Q3 Renewals Campaign",
            "campaign_type": "predictive",
            "status": "active",
            "start_date": today - timedelta(days=30),
            "end_date": today + timedelta(days=30),
            "target_list_size": 500,
            "is_active": True,
        }
    ]
    _insert_ignore(session, Campaign, rows, ["campaign_id"])


def seed_agents(session: Session) -> None:
    rows = [
        {
            "tenant_id": TENANT_ID,
            "connector_id": CONNECTOR_ID,
            "external_id": ext_id,
            "agent_id": ext_id,
            "name": name,
            "team_name": team,
            "bu_id": bu_id,
            "is_active": True,
            "skills": {},
        }
        for ext_id, name, team, bu_id in AGENTS_DATA
    ]
    _insert_ignore(session, Agent, rows, ["tenant_id", "connector_id", "external_id"])


def seed_queues(session: Session) -> None:
    rows = [
        {
            "tenant_id": TENANT_ID,
            "connector_id": CONNECTOR_ID,
            "external_id": ext_id,
            "queue_id": ext_id,
            "name": name,
            "channel": channel,
            "bu_id": bu_id,
            "sla_target_seconds": sla_seconds,
            "sla_target_percent": 80.0,
        }
        for ext_id, name, channel, bu_id, sla_seconds in QUEUES_DATA
    ]
    _insert_ignore(session, Queue, rows, ["tenant_id", "connector_id", "external_id"])


def seed_campaign_contacts(session: Session) -> None:
    random.seed(42)
    rows: list[dict[str, Any]] = []
    for i in range(1, 51):
        first = random.choice(FIRST_NAMES)
        last = random.choice(LAST_NAMES)
        suffix = random.randint(1000000, 9999999)
        phone = f"+2760{suffix}"
        status = random.choice(CONTACT_STATUSES)
        rows.append(
            {
                "contact_id": uuid.UUID(f"00000000-0000-0000-0005-{str(i).zfill(12)}"),
                "tenant_id": TENANT_ID,
                "campaign_id": CAMPAIGN_ID,
                "phone_number": phone,
                "first_name": first,
                "last_name": last,
                "status": status,
                "attempt_count": random.randint(0, 3),
            }
        )
    _insert_ignore(session, CampaignContact, rows, ["contact_id"])


def _pick_disposition(team: str) -> tuple[uuid.UUID, str]:
    options = TEAM_DISPOSITION_WEIGHTS[team]
    exts = [ext for ext, _w in options]
    weights = [w for _ext, w in options]
    ext = random.choices(exts, weights=weights, k=1)[0]
    disp_id, name = DISPOSITION_BY_EXT[ext]
    return disp_id, name


def _build_interaction_row(interaction_idx: int, started_at: datetime) -> dict[str, Any]:
    ext_id, agent_name, team, _bu = random.choice(AGENTS_DATA)
    queue_id, queue_name = TEAM_QUEUE_MAP[team]

    abandoned = random.random() < 0.12
    ring_time_seconds = random.randint(3, 20)
    queue_time_seconds = random.randint(5, 120)

    talk_time_seconds = None
    hold_time_seconds = None
    wrap_time_seconds = None
    duration_seconds = None
    answered_at = None
    ended_at = None
    csat_score = None
    nps_score = None
    fcr = None
    disposition_id = None
    disposition_name = None
    resolution_status = None

    if not abandoned:
        talk_time_seconds = random.randint(60, 900)
        hold_time_seconds = random.randint(0, 120) if random.random() < 0.3 else 0
        wrap_time_seconds = random.randint(15, 120)
        duration_seconds = talk_time_seconds + hold_time_seconds + wrap_time_seconds
        answered_at = started_at + timedelta(seconds=queue_time_seconds + ring_time_seconds)
        ended_at = answered_at + timedelta(seconds=talk_time_seconds + hold_time_seconds + wrap_time_seconds)
        if random.random() < 0.35:
            csat_score = float(random.choices([1, 2, 3, 4, 5], weights=[2, 4, 10, 30, 54], k=1)[0])
        if random.random() < 0.25:
            nps_score = random.choices(range(11), weights=[1, 1, 2, 2, 3, 4, 5, 8, 10, 12, 15], k=1)[0]
        fcr = random.random() < 0.72
        disposition_id, disposition_name = _pick_disposition(team)
        resolution_status = "resolved" if fcr else "unresolved"
    else:
        ended_at = started_at + timedelta(seconds=queue_time_seconds + ring_time_seconds)
        resolution_status = None

    direction = "inbound"
    campaign_id = None
    is_outbound_campaign = False
    right_party_contact = None
    dial_attempt_number = None

    if (
        not abandoned
        and team in ("Collections", "Retentions")
        and random.random() < 0.15
    ):
        is_outbound_campaign = True
        campaign_id = CAMPAIGN_ID
        direction = "outbound"
        right_party_contact = random.random() < 0.60
        dial_attempt_number = random.randint(1, 3)

    transfer_count = 1 if random.random() < 0.08 else 0
    voicemail = disposition_name == "Voicemail"

    return {
        "interaction_id": uuid.UUID(f"00000000-0000-0000-0006-{str(interaction_idx).zfill(12)}"),
        "tenant_id": TENANT_ID,
        "connector_id": CONNECTOR_ID,
        "external_id": str(uuid.uuid4()),
        "platform": "aircall",
        "direction": direction,
        "channel": "voice",
        "agent_id": ext_id,
        "agent_name": agent_name,
        "queue_id": queue_id,
        "queue_name": queue_name,
        "team_name": team,
        "started_at": started_at,
        "ended_at": ended_at,
        "answered_at": answered_at,
        "duration_seconds": duration_seconds,
        "talk_time_seconds": talk_time_seconds,
        "hold_time_seconds": hold_time_seconds,
        "queue_time_seconds": queue_time_seconds,
        "wrap_time_seconds": wrap_time_seconds,
        "ring_time_seconds": ring_time_seconds,
        "transfer_count": transfer_count,
        "transferred": transfer_count > 0,
        "abandoned": abandoned,
        "voicemail": voicemail,
        "csat_score": csat_score,
        "nps_score": nps_score,
        "resolution_status": resolution_status,
        "disposition_id": disposition_id,
        "disposition_name": disposition_name,
        "campaign_id": campaign_id,
        "is_outbound_campaign": is_outbound_campaign,
        "dial_attempt_number": dial_attempt_number,
        "right_party_contact": right_party_contact,
        "fcr": fcr,
        "tags": {},
        "raw_payload": {},
    }


def seed_interactions(session: Session) -> int:
    random.seed(42)
    today = date.today()
    start_date = today - timedelta(days=90)
    interaction_idx = 0
    inserted_total = 0
    batch: list[dict[str, Any]] = []
    batch_size = 500

    current = start_date
    while current <= today:
        dow = current.weekday()
        if dow in (5, 6):
            daily_count = random.randint(20, 60)
        elif dow in (0, 4):
            daily_count = random.randint(80, 140)
        else:
            daily_count = random.randint(100, 180)

        for _ in range(daily_count):
            interaction_idx += 1
            if random.random() < 0.85:
                hour = random.randint(7, 19)
            else:
                hour = random.randint(0, 23)
            minute = random.randint(0, 59)
            second = random.randint(0, 59)
            started_at = datetime(
                current.year,
                current.month,
                current.day,
                hour,
                minute,
                second,
                tzinfo=timezone.utc,
            )
            batch.append(_build_interaction_row(interaction_idx, started_at))

            if len(batch) >= batch_size:
                inserted_total += _insert_ignore(
                    session,
                    Interaction,
                    batch,
                    ["interaction_id"],
                )
                batch = []

        current += timedelta(days=1)

    if batch:
        inserted_total += _insert_ignore(session, Interaction, batch, ["interaction_id"])

    return inserted_total


def main() -> None:
    random.seed(42)
    settings = get_settings()
    demo_password, hashed_password = _resolve_demo_seed_password()
    engine = create_engine(_sync_database_url(), future=True)
    SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    session = SessionLocal()

    try:
        print("Seeding CCPulse demo database...")
        _prepare_database(engine)
        seed_tenant(session)
        seed_business_units(session)
        seed_connector(session)
        login_rows = seed_users(session, demo_password, hashed_password)
        seed_dispositions(session)
        seed_campaign(session)
        seed_agents(session)
        seed_queues(session)
        seed_campaign_contacts(session)
        interactions_inserted = seed_interactions(session)

        print()
        print("=" * 72)
        print("SEED COMPLETE")
        print("=" * 72)
        print(f"Total interactions inserted this run: {interactions_inserted}")
        print()
        if settings.is_production:
            print("Login credentials were seeded. Passwords are not printed in production.")
        else:
            print(f"Login credentials (all passwords: {demo_password}):")
            print("-" * 72)
            print(f"{'Email':<40} {'Password':<16} {'Role'}")
            print("-" * 72)
            for row in login_rows:
                print(f"{row['email']:<40} {row['password']:<16} {row['role']}")
        print()
        print("Data summary:")
        print(f"  Tenant:        CCPulse Demo Contact Centre (slug=demo)")
        print(f"  Business units: 3 (National, Johannesburg, Cape Town)")
        print(f"  Connector:     Demo Aircall (aircall)")
        print(f"  Users:         {len(login_rows)} (4 staff + 8 agents)")
        print(f"  Agents:        {len(AGENTS_DATA)}")
        print(f"  Queues:        5")
        print(f"  Dispositions:  8")
        print(f"  Campaign:      Q3 Renewals Campaign")
        print(f"  Contacts:      50")
        print(f"  Interactions:  ~{interactions_inserted} inserted this run (90-day history)")
        print()
        print("Run instructions:")
        print("  docker-compose build backend && docker-compose up -d backend")
        print("  docker-compose exec backend python backend/seed.py")
        print("=" * 72)
    finally:
        session.close()
        engine.dispose()


if __name__ == "__main__":
    main()
