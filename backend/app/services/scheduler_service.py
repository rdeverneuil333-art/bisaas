from __future__ import annotations

import logging
import uuid
from datetime import date, datetime, time, timedelta, timezone
from typing import Any, Optional
from zoneinfo import ZoneInfo

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.db.models import SavedReport, Tenant, User
from app.db.session import create_engine_from_settings, create_session_factory
from app.services.email_service import EmailService
from app.services import report_service

logger = logging.getLogger("ccaas.analytics.scheduler")

_email_service = EmailService()


def _zone(name: Optional[str]) -> ZoneInfo:
    try:
        return ZoneInfo(name or "UTC")
    except Exception:
        return ZoneInfo("UTC")


def _parse_schedule_time(raw: Any) -> Optional[time]:
    try:
        hour_s, minute_s = str(raw).strip().split(":")[:2]
        return time(int(hour_s), int(minute_s))
    except (TypeError, ValueError):
        return None


def _runs_on(schedule: dict, day: date) -> bool:
    frequency = schedule.get("frequency")
    try:
        if frequency == "daily":
            return True
        if frequency == "weekly":
            dow = schedule.get("day_of_week")
            return dow is not None and day.weekday() == int(dow)
        if frequency == "monthly":
            dom = schedule.get("day_of_month")
            return dom is not None and day.day == int(dom)
    except (TypeError, ValueError):
        return False
    return False


# How long after its send time a report may still go out. The job fires every 15 minutes,
# so this covers off-grid times (e.g. 08:10 is sent at 08:15) and late or missed ticks,
# without sending a report hours late when a schedule is created or edited mid-day.
CATCH_UP_WINDOW = timedelta(minutes=60)


def is_report_due(
    schedule: dict,
    last_run_at: Optional[datetime],
    now_local: datetime,
) -> bool:
    """True on the first scheduler tick within CATCH_UP_WINDOW after the local send time,
    once per scheduled day.

    The old exact HH:MM match never fired for times off the 15-minute grid and skipped the
    whole day whenever a tick started late.
    """
    if not schedule.get("frequency"):
        return False
    send_at = _parse_schedule_time(schedule.get("time"))
    if send_at is None:
        return False
    tz = now_local.tzinfo
    if last_run_at is not None and last_run_at.tzinfo is None:
        last_run_at = last_run_at.replace(tzinfo=timezone.utc)
    # Check yesterday too, so a 23:50 slot is still caught by the 00:00 tick.
    for day in (now_local.date(), now_local.date() - timedelta(days=1)):
        if not _runs_on(schedule, day):
            continue
        scheduled = datetime.combine(day, send_at, tzinfo=tz)
        if not (scheduled <= now_local < scheduled + CATCH_UP_WINDOW):
            continue
        if last_run_at is not None and last_run_at.astimezone(tz).date() >= day:
            return False
        return True
    return False


def rolling_date_range(frequency: str, now_local: datetime) -> tuple[datetime, datetime]:
    """Period a scheduled email covers, relative to the send time in the tenant's timezone.

    daily: the previous full day. weekly: the 7 days before the send day.
    monthly: the previous calendar month. Returned as [start, end) in UTC; end is local
    midnight at the start of the send day, so the send day itself is never partial.
    """
    tz = now_local.tzinfo
    end_local = datetime.combine(now_local.date(), time(0, 0), tzinfo=tz)
    if frequency == "monthly":
        first_this_month = now_local.date().replace(day=1)
        end_local = datetime.combine(first_this_month, time(0, 0), tzinfo=tz)
        start_date = (first_this_month - timedelta(days=1)).replace(day=1)
    elif frequency == "weekly":
        start_date = now_local.date() - timedelta(days=7)
    else:
        start_date = now_local.date() - timedelta(days=1)
    start_local = datetime.combine(start_date, time(0, 0), tzinfo=tz)
    return start_local.astimezone(timezone.utc), end_local.astimezone(timezone.utc)


def _with_rolling_window(report: SavedReport, frequency: str, now_local: datetime) -> SavedReport:
    """Detached copy of the report whose date_range is the rolling window.

    The saved report keeps its own fixed dates (used on screen); only the email changes.
    The copy is never added to a session, so nothing is written back.
    """
    date_from, date_to = rolling_date_range(frequency, now_local)
    config = dict(report.config or {})
    config["date_range"] = {"date_from": date_from.isoformat(), "date_to": date_to.isoformat()}
    return SavedReport(
        report_id=report.report_id,
        tenant_id=report.tenant_id,
        owner_id=report.owner_id,
        name=report.name,
        description=report.description,
        config=config,
        schedule=report.schedule,
        last_run_at=report.last_run_at,
    )


async def _claim_report(
    session: AsyncSession,
    report_id: uuid.UUID,
    observed_last_run_at: Optional[datetime],
    now: datetime,
) -> bool:
    """Atomically mark the report as run for this slot (compare-and-set on last_run_at).

    Every API worker starts its own scheduler. Only the worker whose UPDATE still sees the
    last_run_at it read wins; on Postgres a concurrent UPDATE of the same row blocks until
    the first commits and then re-checks the WHERE clause, so exactly one worker sends.
    """
    condition = (
        SavedReport.last_run_at.is_(None)
        if observed_last_run_at is None
        else SavedReport.last_run_at == observed_last_run_at
    )
    result = await session.execute(
        update(SavedReport)
        .where(SavedReport.report_id == report_id, condition)
        .values(last_run_at=now)
        .execution_options(synchronize_session=False)
    )
    await session.commit()
    return result.rowcount == 1


async def _release_claim(
    session: AsyncSession,
    report_id: uuid.UUID,
    previous_last_run_at: Optional[datetime],
    claimed_at: datetime,
) -> None:
    """Undo a claim after a failed send so the next tick retries the report."""
    await session.execute(
        update(SavedReport)
        .where(SavedReport.report_id == report_id, SavedReport.last_run_at == claimed_at)
        .values(last_run_at=previous_last_run_at)
        .execution_options(synchronize_session=False)
    )
    await session.commit()


def _join_export(content_iterable: Any) -> bytes:
    if isinstance(content_iterable, (bytes, bytearray)):
        return bytes(content_iterable)
    return b"".join(
        chunk if isinstance(chunk, (bytes, bytearray)) else bytes(chunk) for chunk in content_iterable
    )


async def _run_one_report(session_factory, report_id: uuid.UUID, now: datetime) -> None:
    async with session_factory() as session:
        report = (
            await session.execute(select(SavedReport).where(SavedReport.report_id == report_id))
        ).scalar_one_or_none()
        if report is None:
            return
        schedule = dict(report.schedule or {})
        tenant_id = report.tenant_id
        report_name = report.name
        previous_last_run_at = report.last_run_at

        tenant_tz = (
            await session.execute(select(Tenant.timezone).where(Tenant.tenant_id == tenant_id))
        ).scalar_one_or_none()
        now_local = now.astimezone(_zone(tenant_tz))
        if not is_report_due(schedule, previous_last_run_at, now_local):
            return

        recipients = schedule.get("recipients") or []
        if not recipients:
            logger.warning("Scheduled report %s has no recipients; skipping", report_id)
            return

        # Run with the owner's permissions so BU restrictions apply to the emailed data.
        owner = (
            await session.execute(
                select(User).where(
                    User.user_id == report.owner_id,
                    User.tenant_id == tenant_id,
                    User.is_active.is_(True),
                )
            )
        ).scalar_one_or_none()
        if owner is None:
            logger.warning("Scheduled report %s owner is missing or inactive; skipping", report_id)
            return

        if not await _claim_report(session, report_id, previous_last_run_at, now):
            logger.info("Scheduled report %s already claimed by another worker", report_id)
            return

        export_format = schedule.get("format", "csv")
        # Each email covers a rolling period ending at the send day, not the saved fixed dates.
        scheduled_report = _with_rolling_window(report, schedule.get("frequency"), now_local)
        try:
            content_iterable, _media_type, _headers = await report_service.export_report(
                scheduled_report, tenant_id, session, format=export_format, user=owner
            )
            file_bytes = _join_export(content_iterable)
            await _email_service.send_report_export(
                recipients=recipients,
                report_name=report_name,
                format=export_format,
                file_bytes=file_bytes,
            )
        except Exception:
            await session.rollback()
            await _release_claim(session, report_id, previous_last_run_at, now)
            raise

        logger.info(
            "Scheduled report %s (%s) sent to %d recipient(s)",
            report_id,
            report_name,
            len(recipients),
        )


async def run_scheduled_reports() -> None:
    settings = get_settings()
    engine = create_engine_from_settings(settings)
    session_factory = create_session_factory(engine)
    now = datetime.now(timezone.utc)

    async with session_factory() as session:
        # No "schedule != {}" filter: the column is jsonb in Postgres and jsonb <> json raises,
        # which made every run fail there. enabled == "true" already excludes empty schedules.
        stmt = select(SavedReport.report_id, SavedReport.name).where(
            SavedReport.schedule.isnot(None),
            SavedReport.schedule["enabled"].as_string() == "true",
        )
        candidates = [(row.report_id, row.name) for row in (await session.execute(stmt)).all()]

    # Each report gets its own session so one failure cannot poison the rest of the run.
    for report_id, report_name in candidates:
        try:
            await _run_one_report(session_factory, report_id, now)
        except Exception:
            logger.exception("Failed to run scheduled report %s (%s)", report_id, report_name)
