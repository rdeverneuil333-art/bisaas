from __future__ import annotations

import uuid
from typing import Any, Dict, List, Optional

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import (
    DashboardRevision,
    ReportRevision,
    SavedDashboard,
    SavedReport,
    User as UserModel,
)


def _serialize_report_revision(revision: ReportRevision) -> Dict[str, Any]:
    return {
        "revision_id": str(revision.revision_id),
        "report_id": str(revision.report_id),
        "version_number": revision.version_number,
        "name": revision.name,
        "description": revision.description,
        "config": revision.config,
        "schedule": revision.schedule,
        "changed_by": str(revision.changed_by),
        "change_note": revision.change_note,
        "created_at": revision.created_at.isoformat() if revision.created_at else None,
    }


def _serialize_dashboard_revision(revision: DashboardRevision) -> Dict[str, Any]:
    return {
        "revision_id": str(revision.revision_id),
        "dashboard_id": str(revision.dashboard_id),
        "version_number": revision.version_number,
        "name": revision.name,
        "description": revision.description,
        "config": revision.config,
        "changed_by": str(revision.changed_by),
        "change_note": revision.change_note,
        "created_at": revision.created_at.isoformat() if revision.created_at else None,
    }


async def _next_report_version(session: AsyncSession, report_id: uuid.UUID) -> int:
    current = await session.scalar(
        select(func.max(ReportRevision.version_number)).where(ReportRevision.report_id == report_id)
    )
    return int(current or 0) + 1


async def _next_dashboard_version(session: AsyncSession, dashboard_id: uuid.UUID) -> int:
    current = await session.scalar(
        select(func.max(DashboardRevision.version_number)).where(
            DashboardRevision.dashboard_id == dashboard_id
        )
    )
    return int(current or 0) + 1


async def record_report_revision(
    session: AsyncSession,
    report: SavedReport,
    user: UserModel,
    *,
    change_note: Optional[str] = None,
) -> ReportRevision:
    revision = ReportRevision(
        report_id=report.report_id,
        tenant_id=report.tenant_id,
        version_number=await _next_report_version(session, report.report_id),
        name=report.name,
        description=report.description,
        config=report.config or {},
        schedule=report.schedule or {},
        changed_by=user.user_id,
        change_note=change_note,
    )
    session.add(revision)
    return revision


async def record_dashboard_revision(
    session: AsyncSession,
    dashboard: SavedDashboard,
    user: UserModel,
    *,
    change_note: Optional[str] = None,
) -> DashboardRevision:
    revision = DashboardRevision(
        dashboard_id=dashboard.dashboard_id,
        tenant_id=dashboard.tenant_id,
        version_number=await _next_dashboard_version(session, dashboard.dashboard_id),
        name=dashboard.name,
        description=dashboard.description,
        config=dashboard.config or {},
        changed_by=user.user_id,
        change_note=change_note,
    )
    session.add(revision)
    return revision


async def list_report_revisions(
    session: AsyncSession,
    tenant_id: uuid.UUID,
    report_id: uuid.UUID,
) -> List[Dict[str, Any]]:
    rows = (
        await session.execute(
            select(ReportRevision)
            .where(ReportRevision.tenant_id == tenant_id, ReportRevision.report_id == report_id)
            .order_by(ReportRevision.version_number.desc())
        )
    ).scalars().all()
    return [_serialize_report_revision(row) for row in rows]


async def get_report_revision(
    session: AsyncSession,
    tenant_id: uuid.UUID,
    report_id: uuid.UUID,
    version_number: int,
) -> Optional[ReportRevision]:
    return (
        await session.execute(
            select(ReportRevision).where(
                ReportRevision.tenant_id == tenant_id,
                ReportRevision.report_id == report_id,
                ReportRevision.version_number == version_number,
            )
        )
    ).scalar_one_or_none()


async def list_dashboard_revisions(
    session: AsyncSession,
    tenant_id: uuid.UUID,
    dashboard_id: uuid.UUID,
) -> List[Dict[str, Any]]:
    rows = (
        await session.execute(
            select(DashboardRevision)
            .where(
                DashboardRevision.tenant_id == tenant_id,
                DashboardRevision.dashboard_id == dashboard_id,
            )
            .order_by(DashboardRevision.version_number.desc())
        )
    ).scalars().all()
    return [_serialize_dashboard_revision(row) for row in rows]


async def get_dashboard_revision(
    session: AsyncSession,
    tenant_id: uuid.UUID,
    dashboard_id: uuid.UUID,
    version_number: int,
) -> Optional[DashboardRevision]:
    return (
        await session.execute(
            select(DashboardRevision).where(
                DashboardRevision.tenant_id == tenant_id,
                DashboardRevision.dashboard_id == dashboard_id,
                DashboardRevision.version_number == version_number,
            )
        )
    ).scalar_one_or_none()
