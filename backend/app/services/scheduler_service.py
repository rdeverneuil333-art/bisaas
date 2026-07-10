from __future__ import annotations

import logging
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.db.models import SavedReport, Tenant
from app.db.session import create_engine_from_settings, create_session_factory
from app.services.email_service import EmailService
from app.services import report_service

logger = logging.getLogger("ccaas.analytics.scheduler")

_email_service = EmailService()


async def run_scheduled_reports() -> None:
    settings = get_settings()
    engine = create_engine_from_settings(settings)
    session_factory = create_session_factory(engine)

    now = datetime.now(timezone.utc)

    async with session_factory() as session:
        stmt = select(SavedReport).where(
            SavedReport.schedule.isnot(None),
            SavedReport.schedule != {},
            SavedReport.schedule["enabled"].as_string() == "true",
        )
        result = await session.execute(stmt)
        reports = result.scalars().all()

        tenant_ids = {report.tenant_id for report in reports}
        tenant_timezones: dict = {}
        if tenant_ids:
            tenant_rows = await session.execute(
                select(Tenant.tenant_id, Tenant.timezone).where(Tenant.tenant_id.in_(tenant_ids))
            )
            tenant_timezones = {row.tenant_id: row.timezone for row in tenant_rows}

        for report in reports:
            schedule = report.schedule or {}
            tenant_timezone = tenant_timezones.get(report.tenant_id, "UTC")
            try:
                now_local = datetime.now(ZoneInfo(tenant_timezone))
            except Exception:
                now_local = datetime.now(ZoneInfo("UTC"))

            frequency = schedule.get("frequency")
            schedule_time = schedule.get("time")
            if not frequency or not schedule_time:
                continue
            if now_local.strftime("%H:%M") != schedule_time:
                continue

            if report.last_run_at is not None:
                try:
                    last_run_local_date = report.last_run_at.astimezone(
                        ZoneInfo(tenant_timezone)
                    ).date()
                except Exception:
                    last_run_local_date = report.last_run_at.astimezone(ZoneInfo("UTC")).date()
                if last_run_local_date >= now_local.date():
                    continue

            should_run = False
            if frequency == "daily":
                should_run = True
            elif frequency == "weekly":
                day_of_week = schedule.get("day_of_week")
                if day_of_week is not None and now_local.weekday() == int(day_of_week):
                    should_run = True
            elif frequency == "monthly":
                day_of_month = schedule.get("day_of_month")
                if day_of_month is not None and now_local.day == int(day_of_month):
                    should_run = True

            if not should_run:
                continue

            export_format = schedule.get("format", "csv")
            recipients = schedule.get("recipients") or []
            try:
                if not recipients:
                    logger.warning(
                        "Scheduled report %s has no recipients; skipping",
                        report.report_id,
                    )
                    continue

                await report_service.run_report(report, report.tenant_id, session)
                content_iterable, _media_type, _headers = await report_service.export_report(
                    report,
                    report.tenant_id,
                    session,
                    format=export_format,
                )
                if isinstance(content_iterable, (bytes, bytearray)):
                    file_bytes = bytes(content_iterable)
                elif isinstance(content_iterable, list):
                    file_bytes = b"".join(
                        chunk if isinstance(chunk, (bytes, bytearray)) else bytes(chunk)
                        for chunk in content_iterable
                    )
                else:
                    file_bytes = b"".join(content_iterable)

                await _email_service.send_report_export(
                    recipients=recipients,
                    report_name=report.name,
                    format=export_format,
                    file_bytes=file_bytes,
                )

                await session.execute(
                    update(SavedReport)
                    .where(SavedReport.report_id == report.report_id)
                    .values(last_run_at=now)
                )
                await session.commit()
                logger.info(
                    "Scheduled report %s (%s) sent to %d recipient(s)",
                    report.report_id,
                    report.name,
                    len(recipients),
                )
            except Exception:
                logger.exception(
                    "Failed to run scheduled report %s (%s)",
                    report.report_id,
                    report.name,
                )
                await session.rollback()
