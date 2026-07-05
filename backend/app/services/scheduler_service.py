from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone

from sqlalchemy import and_, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.db.models import SavedReport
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
            or_(
                SavedReport.last_run_at.is_(None),
                and_(
                    SavedReport.schedule["frequency"].as_string() == "daily",
                    SavedReport.last_run_at < now - timedelta(hours=23),
                ),
                and_(
                    SavedReport.schedule["frequency"].as_string() == "weekly",
                    SavedReport.last_run_at < now - timedelta(days=6, hours=23),
                ),
                and_(
                    SavedReport.schedule["frequency"].as_string() == "monthly",
                    SavedReport.last_run_at < now - timedelta(days=28),
                ),
            ),
        )
        result = await session.execute(stmt)
        reports = result.scalars().all()

        for report in reports:
            schedule = report.schedule or {}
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
