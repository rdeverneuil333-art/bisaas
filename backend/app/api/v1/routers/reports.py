from __future__ import annotations

import json
import uuid
from datetime import datetime
from typing import Any, Dict, List, Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, update, delete

from app.core.security import get_current_user, require_roles
from app.db.models import SavedReport, User as UserModel
from app.db.session import get_session
from app.services.config_version_service import (
    get_report_revision,
    list_report_revisions,
    record_report_revision,
)
from app.services.report_drilldown import get_report_drilldown
from app.services.report_service import (
    content_disposition_attachment,
    export_report,
    list_report_templates,
    run_report_with_chart,
)
from app.metrics.compatibility import validate_report_selection


def _validate_report_config(config: Dict[str, Any]) -> None:
    metrics = config.get("metrics") or []
    group_by = config.get("group_by") or "summary"
    issues = validate_report_selection(metrics, group_by=group_by)
    if issues:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"message": "Incompatible report configuration", "issues": issues},
        )


router = APIRouter(prefix="/reports", tags=["reports"])


class ReportCreateRequest(BaseModel):
    name: str
    description: Optional[str] = None
    config: Dict[str, Any]
    schedule: Optional[Dict[str, Any]] = None


@router.get("")
async def list_reports(
    user: UserModel = Depends(require_roles("admin", "supervisor", "analyst", "viewer")),
    session: AsyncSession = Depends(get_session),
) -> Dict[str, Any]:
    stmt = select(SavedReport).where(SavedReport.tenant_id == user.tenant_id).order_by(SavedReport.created_at.desc())
    rows = (await session.execute(stmt)).scalars().all()
    return {
        "items": [
            {
                "report_id": str(r.report_id),
                "name": r.name,
                "description": r.description,
                "config": r.config,
                "schedule": r.schedule,
                "last_run_at": r.last_run_at.isoformat() if r.last_run_at else None,
            }
            for r in rows
        ]
    }


@router.post("")
async def create_report(
    body: ReportCreateRequest,
    user: UserModel = Depends(require_roles("admin", "supervisor", "analyst")),
    session: AsyncSession = Depends(get_session),
) -> Dict[str, Any]:
    _validate_report_config(body.config)
    report_id = uuid.uuid4()
    report = SavedReport(
        report_id=report_id,
        tenant_id=user.tenant_id,
        owner_id=user.user_id,
        name=body.name,
        description=body.description,
        config=body.config,
        schedule=body.schedule or {},
    )
    session.add(report)
    await session.flush()
    await record_report_revision(session, report, user, change_note="Initial save")
    await session.commit()
    return {"report_id": str(report_id), "status": "ok"}


@router.get("/templates")
async def list_templates(
    user: UserModel = Depends(require_roles("admin", "supervisor", "analyst", "viewer")),
) -> Dict[str, Any]:
    return {"items": list_report_templates()}


@router.get("/{report_id}")
async def get_report(
    report_id: str,
    user: UserModel = Depends(require_roles("admin", "supervisor", "analyst", "viewer")),
    session: AsyncSession = Depends(get_session),
) -> Dict[str, Any]:
    rid = uuid.UUID(report_id)
    stmt = select(SavedReport).where(SavedReport.tenant_id == user.tenant_id, SavedReport.report_id == rid)
    row = await session.execute(stmt)
    report = row.scalar_one_or_none()
    if not report:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Report not found")
    return {
        "report_id": str(report.report_id),
        "name": report.name,
        "description": report.description,
        "config": report.config,
        "schedule": report.schedule,
        "last_run_at": report.last_run_at.isoformat() if report.last_run_at else None,
    }


@router.put("/{report_id}")
async def update_report(
    report_id: str,
    body: ReportCreateRequest,
    user: UserModel = Depends(require_roles("admin", "supervisor", "analyst")),
    session: AsyncSession = Depends(get_session),
) -> Dict[str, Any]:
    _validate_report_config(body.config)
    rid = uuid.UUID(report_id)
    stmt = select(SavedReport).where(SavedReport.tenant_id == user.tenant_id, SavedReport.report_id == rid)
    report = (await session.execute(stmt)).scalar_one_or_none()
    if not report:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Report not found")

    report.name = body.name
    report.description = body.description
    report.config = body.config
    report.schedule = body.schedule or {}
    await record_report_revision(session, report, user, change_note="Saved changes")
    await session.commit()
    return {"status": "ok"}


@router.delete("/{report_id}")
async def delete_report(
    report_id: str,
    user: UserModel = Depends(require_roles("admin", "supervisor", "analyst")),
    session: AsyncSession = Depends(get_session),
) -> Dict[str, Any]:
    rid = uuid.UUID(report_id)
    await session.execute(delete(SavedReport).where(SavedReport.tenant_id == user.tenant_id, SavedReport.report_id == rid))
    await session.commit()
    return {"status": "ok"}


@router.post("/{report_id}/run")
async def run_report_endpoint(
    report_id: str,
    user: UserModel = Depends(require_roles("admin", "supervisor", "analyst")),
    session: AsyncSession = Depends(get_session),
) -> Dict[str, Any]:
    rid = uuid.UUID(report_id)
    stmt = select(SavedReport).where(SavedReport.tenant_id == user.tenant_id, SavedReport.report_id == rid)
    row = await session.execute(stmt)
    report = row.scalar_one_or_none()
    if not report:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Report not found")
    _validate_report_config(report.config or {})
    data, chart_config = await run_report_with_chart(report, user.tenant_id, session, user=user)
    await session.execute(update(SavedReport).where(SavedReport.report_id == rid).values(last_run_at=datetime.utcnow()))
    await session.commit()
    return {"report_id": report_id, "data": data, "chart_config": chart_config}


@router.get("/{report_id}/view")
async def view_report_endpoint(
    report_id: str,
    user: UserModel = Depends(require_roles("admin", "supervisor", "analyst", "viewer")),
    session: AsyncSession = Depends(get_session),
) -> Dict[str, Any]:
    rid = uuid.UUID(report_id)
    stmt = select(SavedReport).where(SavedReport.tenant_id == user.tenant_id, SavedReport.report_id == rid)
    row = await session.execute(stmt)
    report = row.scalar_one_or_none()
    if not report:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Report not found")
    _validate_report_config(report.config or {})
    data, chart_config = await run_report_with_chart(report, user.tenant_id, session, user=user)
    generated_at = datetime.utcnow()
    await session.execute(update(SavedReport).where(SavedReport.report_id == rid).values(last_run_at=generated_at))
    await session.commit()
    return {
        "report_id": report_id,
        "name": report.name,
        "description": report.description,
        "config": report.config,
        "data": data,
        "chart_config": chart_config,
        "generated_at": generated_at.isoformat() + "Z",
    }


@router.get("/{report_id}/versions")
async def list_report_versions(
    report_id: str,
    user: UserModel = Depends(require_roles("admin", "supervisor", "analyst", "viewer")),
    session: AsyncSession = Depends(get_session),
) -> Dict[str, Any]:
    rid = uuid.UUID(report_id)
    exists = (
        await session.execute(
            select(SavedReport.report_id).where(
                SavedReport.tenant_id == user.tenant_id, SavedReport.report_id == rid
            )
        )
    ).scalar_one_or_none()
    if not exists:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Report not found")
    items = await list_report_revisions(session, user.tenant_id, rid)
    return {"items": items}


@router.get("/{report_id}/versions/{version_number}")
async def get_report_version(
    report_id: str,
    version_number: int,
    user: UserModel = Depends(require_roles("admin", "supervisor", "analyst", "viewer")),
    session: AsyncSession = Depends(get_session),
) -> Dict[str, Any]:
    rid = uuid.UUID(report_id)
    revision = await get_report_revision(session, user.tenant_id, rid, version_number)
    if not revision:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Version not found")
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


@router.post("/{report_id}/versions/{version_number}/restore")
async def restore_report_version(
    report_id: str,
    version_number: int,
    user: UserModel = Depends(require_roles("admin", "supervisor", "analyst")),
    session: AsyncSession = Depends(get_session),
) -> Dict[str, Any]:
    rid = uuid.UUID(report_id)
    revision = await get_report_revision(session, user.tenant_id, rid, version_number)
    if not revision:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Version not found")

    stmt = select(SavedReport).where(SavedReport.tenant_id == user.tenant_id, SavedReport.report_id == rid)
    report = (await session.execute(stmt)).scalar_one_or_none()
    if not report:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Report not found")

    _validate_report_config(revision.config or {})
    report.name = revision.name
    report.description = revision.description
    report.config = revision.config or {}
    report.schedule = revision.schedule or {}
    await record_report_revision(
        session,
        report,
        user,
        change_note=f"Restored version {version_number}",
    )
    await session.commit()
    return {"status": "ok", "version_number": version_number}


@router.get("/{report_id}/drill-down")
async def report_drilldown_endpoint(
    report_id: str,
    metric: str = Query(..., min_length=1),
    row: Optional[str] = Query(default=None, description="JSON object with row dimension values"),
    limit: int = Query(default=50, ge=1, le=200),
    cursor: Optional[str] = Query(default=None),
    user: UserModel = Depends(require_roles("admin", "supervisor", "analyst", "viewer")),
    session: AsyncSession = Depends(get_session),
) -> Dict[str, Any]:
    rid = uuid.UUID(report_id)
    stmt = select(SavedReport).where(SavedReport.tenant_id == user.tenant_id, SavedReport.report_id == rid)
    report = (await session.execute(stmt)).scalar_one_or_none()
    if not report:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Report not found")
    _validate_report_config(report.config or {})
    return await get_report_drilldown(
        report,
        user.tenant_id,
        session,
        user,
        metric_id=metric,
        row_json=row,
        limit=limit,
        cursor=cursor,
    )


@router.get("/{report_id}/export")
async def export_report_endpoint(
    report_id: str,
    format: Literal["csv", "xlsx", "pdf"] = Query(default="csv"),
    user: UserModel = Depends(require_roles("admin", "supervisor", "analyst")),
    session: AsyncSession = Depends(get_session),
) -> Response:
    rid = uuid.UUID(report_id)
    stmt = select(SavedReport).where(SavedReport.tenant_id == user.tenant_id, SavedReport.report_id == rid)
    row = await session.execute(stmt)
    report = row.scalar_one_or_none()
    if not report:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Report not found")
    _validate_report_config(report.config or {})

    filename = f"{report.name or 'report'}_{rid}.{format}"
    content_iterable, media_type, headers = await export_report(
        report, user.tenant_id, session, format=format, user=user
    )
    return StreamingResponse(
        content_iterable,
        media_type=media_type,
        headers=headers | {"Content-Disposition": content_disposition_attachment(filename)},
    )

