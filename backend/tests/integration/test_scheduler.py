"""Scheduled report delivery (app.services.scheduler_service.run_scheduled_reports).

Notes:
- `schedule.enabled` is stored as the string "true" here. The frontend sends a JSON boolean; Postgres `->>`
  renders both as 'true', but SQLite's JSON_EXTRACT does not, so the string form is used for SQLite tests.
- The job is registered in app.main with CronTrigger(minute="*/15") and runs inside the API process.
"""
from __future__ import annotations

import asyncio
import uuid
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import select

from app.db.models import SavedReport

pytestmark = pytest.mark.anyio

# The saved (fixed) range. Scheduled emails ignore it and use a rolling window instead.
DAY = {"date_from": "2026-03-23T00:00:00+00:00", "date_to": "2026-03-24T00:00:00+00:00"}
CONFIG = {"metrics": ["total_interactions"], "group_by": "agent", "date_range": DAY}
# The default clock is Wed 2026-03-25 08:00 UTC, so a daily email covers 2026-03-24.
YESTERDAY = datetime(2026, 3, 24, 10, 0, tzinfo=timezone.utc)


class _Clock:
    def __init__(self):
        self.now_utc = datetime(2026, 3, 25, 8, 0, tzinfo=timezone.utc)  # Wednesday


@pytest.fixture
def sched(monkeypatch, test_db):
    import app.services.scheduler_service as svc

    clock = _Clock()
    sent: list[dict] = []

    class FrozenDatetime(datetime):
        @classmethod
        def now(cls, tz=None):
            return clock.now_utc.astimezone(tz) if tz else clock.now_utc.replace(tzinfo=None)

    async def fake_send(**kwargs):
        await asyncio.sleep(0)  # yield like a real SMTP call
        sent.append(kwargs)

    monkeypatch.setattr(svc, "datetime", FrozenDatetime)
    monkeypatch.setattr(svc, "create_engine_from_settings", lambda *_a, **_k: test_db.bind)
    monkeypatch.setattr(svc._email_service, "send_report_export", fake_send)
    return svc, clock, sent


async def _report(test_db, tenant, owner, schedule: dict, name="Daily agents", config=None) -> SavedReport:
    r = SavedReport(
        report_id=uuid.uuid4(),
        tenant_id=tenant.tenant_id,
        owner_id=owner.user_id,
        name=name,
        config=config or CONFIG,
        schedule={"enabled": "true", "format": "csv", "recipients": ["ops@example.com"], **schedule},
    )
    test_db.add(r)
    await test_db.commit()
    return r


@pytest.fixture
async def org(factory):
    t = await factory.tenant()
    c = await factory.connector(t)
    await factory.interaction(t, c, agent_id="ag-1", agent_name="Alice", started_at=YESTERDAY)
    owner = await factory.user(t, role="analyst")
    return t, c, owner


async def _last_run(test_db, report) -> datetime | None:
    return (
        await test_db.execute(
            select(SavedReport.last_run_at).where(SavedReport.report_id == report.report_id).execution_options(
                populate_existing=True
            )
        )
    ).scalar_one()


async def test_daily_report_due_now_is_emailed_and_marked_run(sched, org, test_db):
    svc, clock, sent = sched
    t, _, owner = org
    r = await _report(test_db, t, owner, {"frequency": "daily", "time": "08:00"})
    await svc.run_scheduled_reports()
    assert len(sent) == 1
    assert sent[0]["recipients"] == ["ops@example.com"]
    assert sent[0]["report_name"] == "Daily agents"
    assert sent[0]["format"] == "csv"
    assert b"Alice" in sent[0]["file_bytes"]
    assert await _last_run(test_db, r) is not None


@pytest.mark.parametrize("fmt,magic", [("xlsx", b"PK"), ("pdf", b"%PDF-")])
async def test_report_is_attached_in_requested_format(sched, org, test_db, fmt, magic):
    svc, _, sent = sched
    t, _, owner = org
    await _report(test_db, t, owner, {"frequency": "daily", "time": "08:00", "format": fmt})
    await svc.run_scheduled_reports()
    assert sent[0]["format"] == fmt
    assert sent[0]["file_bytes"].startswith(magic)


async def test_not_sent_when_time_does_not_match(sched, org, test_db):
    svc, _, sent = sched
    t, _, owner = org
    await _report(test_db, t, owner, {"frequency": "daily", "time": "09:00"})
    await svc.run_scheduled_reports()
    assert sent == []


async def test_schedule_time_uses_tenant_timezone(sched, factory, test_db):
    svc, clock, sent = sched
    t = await factory.tenant(timezone="Africa/Johannesburg")  # UTC+2, no DST
    owner = await factory.user(t)
    await _report(test_db, t, owner, {"frequency": "daily", "time": "10:00"})
    clock.now_utc = datetime(2026, 3, 25, 10, 0, tzinfo=timezone.utc)  # 12:00 local
    await svc.run_scheduled_reports()
    assert sent == []
    clock.now_utc = datetime(2026, 3, 25, 8, 0, tzinfo=timezone.utc)  # 10:00 local
    await svc.run_scheduled_reports()
    assert len(sent) == 1


async def test_not_sent_twice_on_the_same_day(sched, org, test_db):
    svc, _, sent = sched
    t, _, owner = org
    await _report(test_db, t, owner, {"frequency": "daily", "time": "08:00"})
    await svc.run_scheduled_reports()
    await svc.run_scheduled_reports()
    assert len(sent) == 1


async def test_sent_again_next_day(sched, org, test_db):
    svc, clock, sent = sched
    t, _, owner = org
    await _report(test_db, t, owner, {"frequency": "daily", "time": "08:00"})
    await svc.run_scheduled_reports()
    clock.now_utc += timedelta(days=1)
    await svc.run_scheduled_reports()
    assert len(sent) == 2


async def test_weekly_runs_only_on_configured_weekday(sched, org, test_db):
    svc, clock, sent = sched
    t, _, owner = org
    await _report(test_db, t, owner, {"frequency": "weekly", "time": "08:00", "day_of_week": 3})  # Thursday, 0=Mon
    await svc.run_scheduled_reports()  # Wednesday
    assert sent == []
    clock.now_utc += timedelta(days=1)  # Thursday
    await svc.run_scheduled_reports()
    assert len(sent) == 1


async def test_monthly_runs_only_on_configured_day(sched, org, test_db):
    svc, clock, sent = sched
    t, _, owner = org
    await _report(test_db, t, owner, {"frequency": "monthly", "time": "08:00", "day_of_month": 26})
    await svc.run_scheduled_reports()  # 25th
    assert sent == []
    clock.now_utc += timedelta(days=1)
    await svc.run_scheduled_reports()
    assert len(sent) == 1


@pytest.mark.parametrize(
    "schedule",
    [
        {"enabled": "false", "frequency": "daily", "time": "08:00"},
        {"frequency": "daily"},  # no time
        {"time": "08:00"},  # no frequency
        {"frequency": "hourly", "time": "08:00"},  # unknown frequency
    ],
)
async def test_disabled_or_incomplete_schedules_are_skipped(sched, org, test_db, schedule):
    svc, _, sent = sched
    t, _, owner = org
    await _report(test_db, t, owner, schedule)
    await svc.run_scheduled_reports()
    assert sent == []


async def test_report_without_recipients_is_skipped_and_not_marked_run(sched, org, test_db):
    svc, _, sent = sched
    t, _, owner = org
    r = await _report(test_db, t, owner, {"frequency": "daily", "time": "08:00", "recipients": []})
    await svc.run_scheduled_reports()
    assert sent == []
    assert await _last_run(test_db, r) is None


async def test_one_failing_report_does_not_block_others(sched, org, test_db, monkeypatch):
    svc, _, sent = sched
    t, _, owner = org
    bad = await _report(test_db, t, owner, {"frequency": "daily", "time": "08:00"}, name="bad")
    good = await _report(test_db, t, owner, {"frequency": "daily", "time": "08:00"}, name="good")
    real_export = svc.report_service.export_report

    async def flaky_export(report, *a, **k):
        if report.name == "bad":
            raise RuntimeError("boom")
        return await real_export(report, *a, **k)

    monkeypatch.setattr(svc.report_service, "export_report", flaky_export)
    await svc.run_scheduled_reports()
    assert [s["report_name"] for s in sent] == ["good"]
    assert await _last_run(test_db, bad) is None
    assert await _last_run(test_db, good) is not None


async def test_scheduler_is_registered_every_15_minutes(monkeypatch):
    import app.main as main

    calls = {}

    class FakeScheduler:
        def add_job(self, func, trigger, id, replace_existing):
            calls.update(func=func, trigger=trigger, id=id)

        def start(self):
            calls["started"] = True

    monkeypatch.setattr(main, "scheduler", FakeScheduler())
    await main.start_scheduler()
    assert calls["id"] == "scheduled_reports"
    assert calls["func"] is main.run_scheduled_reports
    assert calls["started"] is True
    assert str(calls["trigger"].fields[6]) == "*/15"  # minute field


async def test_off_boundary_schedule_time_is_still_sent(sched, org, test_db):
    svc, clock, sent = sched
    t, _, owner = org
    await _report(test_db, t, owner, {"frequency": "daily", "time": "08:10"})
    start = datetime(2026, 3, 25, 0, 0, tzinfo=timezone.utc)
    for slot in range(24 * 4):  # every cron fire in one day
        clock.now_utc = start + timedelta(minutes=15 * slot)
        await svc.run_scheduled_reports()
    assert len(sent) == 1


async def test_concurrent_scheduler_runs_send_once(sched, org, test_db):
    svc, _, sent = sched
    t, _, owner = org
    await _report(test_db, t, owner, {"frequency": "daily", "time": "08:00"})
    await asyncio.gather(svc.run_scheduled_reports(), svc.run_scheduled_reports())
    assert len(sent) == 1


async def test_scheduled_export_respects_owner_bu(sched, factory, test_db):
    svc, _, sent = sched
    t = await factory.tenant()
    c = await factory.connector(t)
    north = await factory.bu(t, "North")
    south = await factory.bu(t, "South")
    await factory.agent(t, c, "a-north", bu=north)
    await factory.agent(t, c, "a-south", bu=south)
    await factory.interaction(t, c, agent_id="a-north", agent_name="North Agent", started_at=YESTERDAY)
    await factory.interaction(t, c, agent_id="a-south", agent_name="South Agent", started_at=YESTERDAY)
    owner = await factory.user(t, role="analyst", bu_ids=[north.bu_id])
    await _report(test_db, t, owner, {"frequency": "daily", "time": "08:00"})
    await svc.run_scheduled_reports()
    assert b"North Agent" in sent[0]["file_bytes"]
    assert b"South Agent" not in sent[0]["file_bytes"]


# --- rolling window --------------------------------------------------------


@pytest.mark.parametrize(
    "frequency,now_local,expected",
    [
        # Wed 25 Mar 08:00 -> previous day
        ("daily", datetime(2026, 3, 25, 8, 0, tzinfo=timezone.utc), ("2026-03-24", "2026-03-25")),
        # -> the 7 days before the send day
        ("weekly", datetime(2026, 3, 25, 8, 0, tzinfo=timezone.utc), ("2026-03-18", "2026-03-25")),
        # -> previous calendar month, also across a year boundary
        ("monthly", datetime(2026, 3, 1, 8, 0, tzinfo=timezone.utc), ("2026-02-01", "2026-03-01")),
        ("monthly", datetime(2026, 1, 15, 8, 0, tzinfo=timezone.utc), ("2025-12-01", "2026-01-01")),
    ],
)
def test_rolling_date_range(frequency, now_local, expected):
    from app.services.scheduler_service import rolling_date_range

    start, end = rolling_date_range(frequency, now_local)
    assert (start.date().isoformat(), end.date().isoformat()) == expected
    assert start.time().isoformat() == end.time().isoformat() == "00:00:00"


def test_rolling_date_range_uses_tenant_local_midnight():
    from zoneinfo import ZoneInfo

    from app.services.scheduler_service import rolling_date_range

    now_local = datetime(2026, 3, 25, 10, 0, tzinfo=ZoneInfo("Africa/Johannesburg"))  # UTC+2
    start, end = rolling_date_range("daily", now_local)
    assert start == datetime(2026, 3, 23, 22, 0, tzinfo=timezone.utc)
    assert end == datetime(2026, 3, 24, 22, 0, tzinfo=timezone.utc)


async def test_daily_email_covers_previous_day_not_saved_range(sched, factory, test_db):
    svc, _, sent = sched
    t = await factory.tenant()
    c = await factory.connector(t)
    owner = await factory.user(t, role="analyst")
    # Inside the saved fixed range (23 Mar) but outside the rolling window.
    await factory.interaction(t, c, agent_id="old", agent_name="Saved Range Agent")
    await factory.interaction(t, c, agent_id="new", agent_name="Yesterday Agent", started_at=YESTERDAY)
    # On the send day itself: excluded, the window ends at local midnight.
    await factory.interaction(
        t, c, agent_id="today", agent_name="Today Agent", started_at=datetime(2026, 3, 25, 7, 0, tzinfo=timezone.utc)
    )
    await _report(test_db, t, owner, {"frequency": "daily", "time": "08:00"})
    await svc.run_scheduled_reports()
    body = sent[0]["file_bytes"]
    assert b"Yesterday Agent" in body
    assert b"Saved Range Agent" not in body
    assert b"Today Agent" not in body


async def test_weekly_email_covers_previous_seven_days(sched, factory, test_db):
    svc, _, sent = sched
    t = await factory.tenant()
    c = await factory.connector(t)
    owner = await factory.user(t, role="analyst")
    await factory.interaction(
        t, c, agent_id="in", agent_name="In Week", started_at=datetime(2026, 3, 18, 9, 0, tzinfo=timezone.utc)
    )
    await factory.interaction(
        t, c, agent_id="out", agent_name="Too Old", started_at=datetime(2026, 3, 17, 23, 0, tzinfo=timezone.utc)
    )
    await _report(test_db, t, owner, {"frequency": "weekly", "time": "08:00", "day_of_week": 2})  # Wednesday
    await svc.run_scheduled_reports()
    body = sent[0]["file_bytes"]
    assert b"In Week" in body and b"Too Old" not in body


async def test_scheduled_run_does_not_change_saved_date_range(sched, org, test_db):
    svc, _, sent = sched
    t, _, owner = org
    r = await _report(test_db, t, owner, {"frequency": "daily", "time": "08:00"})
    await svc.run_scheduled_reports()
    assert len(sent) == 1
    saved = (
        await test_db.execute(
            select(SavedReport.config).where(SavedReport.report_id == r.report_id).execution_options(
                populate_existing=True
            )
        )
    ).scalar_one()
    assert saved["date_range"] == DAY
