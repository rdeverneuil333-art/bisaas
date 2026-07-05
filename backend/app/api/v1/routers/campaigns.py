from __future__ import annotations

from datetime import date, datetime
import uuid
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel
from sqlalchemy import case, func, literal, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import require_roles
from app.db.models import Campaign, Interaction, User as UserModel
from app.db.session import get_session
from app.services.bu_access_service import BUAccessService
from app.services.metrics_engine import MetricFilters, MetricsEngine
from app.tenancy.dependencies import tenant_required


router = APIRouter(prefix="/campaigns", tags=["campaigns"])

PERFORMANCE_METRIC_NAMES = (
    "total_dials",
    "contacts_reached",
    "contact_rate",
    "right_party_contacts",
    "right_party_contact_rate",
    "conversion_rate",
    "callbacks_set",
    "dials_per_hour",
    "avg_outbound_handle_time",
    "list_penetration",
)

OVERVIEW_METRIC_NAMES = (
    "total_dials",
    "contact_rate",
    "right_party_contact_rate",
    "conversion_rate",
    "dials_per_hour",
    "callbacks_set",
)


class CampaignCreateRequest(BaseModel):
    name: str
    campaign_type: str
    status: str = "draft"
    start_date: Optional[date] = None
    end_date: Optional[date] = None
    target_list_size: Optional[int] = None
    dial_mode: Optional[str] = None
    caller_id: Optional[str] = None
    settings: Optional[dict[str, Any]] = None


class CampaignUpdateRequest(BaseModel):
    name: Optional[str] = None
    status: Optional[str] = None
    end_date: Optional[date] = None
    target_list_size: Optional[int] = None
    dial_mode: Optional[str] = None
    caller_id: Optional[str] = None
    settings: Optional[dict[str, Any]] = None


def _campaign_dict(c: Campaign) -> Dict[str, Any]:
    return {
        "campaign_id": str(c.campaign_id),
        "tenant_id": str(c.tenant_id),
        "connector_id": str(c.connector_id) if c.connector_id else None,
        "external_id": c.external_id,
        "name": c.name,
        "campaign_type": c.campaign_type,
        "status": c.status,
        "start_date": c.start_date.isoformat() if c.start_date else None,
        "end_date": c.end_date.isoformat() if c.end_date else None,
        "target_list_size": c.target_list_size,
        "dial_mode": c.dial_mode,
        "caller_id": c.caller_id,
        "is_active": c.is_active,
        "settings": c.settings or {},
        "created_at": c.created_at.isoformat() if c.created_at else None,
        "updated_at": c.updated_at.isoformat() if c.updated_at else None,
    }


async def _get_campaign_or_404(
    session: AsyncSession, tenant_id: uuid.UUID, campaign_id: str
) -> Campaign:
    cid = uuid.UUID(campaign_id)
    row = await session.execute(
        select(Campaign).where(Campaign.tenant_id == tenant_id, Campaign.campaign_id == cid)
    )
    campaign = row.scalar_one_or_none()
    if campaign is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Campaign not found")
    return campaign


async def _compute_metrics(
    session: AsyncSession,
    tenant_id: uuid.UUID,
    filters: MetricFilters,
    user: UserModel,
    metric_names: tuple[str, ...],
) -> Dict[str, Any]:
    engine = MetricsEngine(session)
    metrics: Dict[str, Any] = {}
    for name in metric_names:
        metrics[name] = await engine.compute(name, tenant_id, filters, user=user)
    return metrics


@router.get("")
async def list_campaigns(
    status: Optional[str] = Query(default=None),
    date_from: Optional[datetime] = Query(default=None),
    date_to: Optional[datetime] = Query(default=None),
    user: UserModel = Depends(require_roles("admin", "supervisor", "analyst", "viewer")),
    session: AsyncSession = Depends(get_session),
    _tenant=Depends(tenant_required),
) -> Dict[str, Any]:
    stmt = select(Campaign).where(Campaign.tenant_id == user.tenant_id)
    if status:
        stmt = stmt.where(Campaign.status == status)
    stmt = stmt.order_by(Campaign.created_at.desc())
    campaigns = (await session.execute(stmt)).scalars().all()

    items: List[Dict[str, Any]] = [_campaign_dict(c) for c in campaigns]
    overview: Optional[Dict[str, Any]] = None

    if date_from is not None and date_to is not None:
        base_filters = MetricFilters(date_from=date_from, date_to=date_to, campaign_ids=None)
        overview = await _compute_metrics(
            session, user.tenant_id, base_filters, user, OVERVIEW_METRIC_NAMES
        )
        enriched: List[Dict[str, Any]] = []
        for item, campaign in zip(items, campaigns):
            row = dict(item)
            campaign_filters = MetricFilters(
                date_from=date_from,
                date_to=date_to,
                campaign_ids=[str(campaign.campaign_id)],
            )
            row["total_dials"] = await MetricsEngine(session).compute(
                "total_dials", user.tenant_id, campaign_filters, user=user
            )
            row["contact_rate"] = await MetricsEngine(session).compute(
                "contact_rate", user.tenant_id, campaign_filters, user=user
            )
            row["right_party_contact_rate"] = await MetricsEngine(session).compute(
                "right_party_contact_rate", user.tenant_id, campaign_filters, user=user
            )
            row["conversion_rate"] = await MetricsEngine(session).compute(
                "conversion_rate", user.tenant_id, campaign_filters, user=user
            )
            row["avg_outbound_handle_time"] = await MetricsEngine(session).compute(
                "avg_outbound_handle_time", user.tenant_id, campaign_filters, user=user
            )
            enriched.append(row)
        items = enriched

    response: Dict[str, Any] = {"items": items}
    if overview is not None:
        response["overview"] = overview
    return response


@router.get("/{campaign_id}")
async def get_campaign(
    campaign_id: str,
    user: UserModel = Depends(require_roles("admin", "supervisor", "analyst", "viewer")),
    session: AsyncSession = Depends(get_session),
    _tenant=Depends(tenant_required),
) -> Dict[str, Any]:
    campaign = await _get_campaign_or_404(session, user.tenant_id, campaign_id)
    return _campaign_dict(campaign)


@router.get("/{campaign_id}/performance")
async def campaign_performance(
    campaign_id: str,
    date_from: datetime = Query(...),
    date_to: datetime = Query(...),
    user: UserModel = Depends(require_roles("admin", "supervisor", "analyst", "viewer")),
    session: AsyncSession = Depends(get_session),
    _tenant=Depends(tenant_required),
) -> Dict[str, Any]:
    await _get_campaign_or_404(session, user.tenant_id, campaign_id)
    filters = MetricFilters(
        date_from=date_from,
        date_to=date_to,
        campaign_ids=[campaign_id],
    )
    metrics = await _compute_metrics(
        session, user.tenant_id, filters, user, PERFORMANCE_METRIC_NAMES
    )
    return {"metrics": metrics}


@router.get("/{campaign_id}/dispositions")
async def campaign_dispositions(
    campaign_id: str,
    date_from: datetime = Query(...),
    date_to: datetime = Query(...),
    user: UserModel = Depends(require_roles("admin", "supervisor", "analyst", "viewer")),
    session: AsyncSession = Depends(get_session),
    _tenant=Depends(tenant_required),
) -> Dict[str, Any]:
    await _get_campaign_or_404(session, user.tenant_id, campaign_id)
    engine = MetricsEngine(session)
    filters = MetricFilters(
        date_from=date_from,
        date_to=date_to,
        campaign_ids=[campaign_id],
    )
    preds = engine._outbound_predicates(user.tenant_id, filters)
    stmt = (
        select(
            Interaction.disposition_name.label("disposition_name"),
            func.count(literal(1)).label("count"),
        )
        .select_from(Interaction)
        .where(*preds, Interaction.disposition_name.isnot(None))
        .group_by(Interaction.disposition_name)
        .order_by(func.count(literal(1)).desc())
    )
    stmt = await BUAccessService().apply_bu_filter(stmt, user, Interaction, session)
    rows = (await session.execute(stmt)).all()
    total = sum(int(r.count) for r in rows) or 1
    items = [
        {
            "disposition_name": str(r.disposition_name),
            "count": int(r.count),
            "pct": round(int(r.count) / total * 100.0, 1),
        }
        for r in rows
    ]
    return {"items": items}


@router.get("/{campaign_id}/agents")
async def campaign_agents(
    campaign_id: str,
    date_from: datetime = Query(...),
    date_to: datetime = Query(...),
    user: UserModel = Depends(require_roles("admin", "supervisor", "analyst", "viewer")),
    session: AsyncSession = Depends(get_session),
    _tenant=Depends(tenant_required),
) -> Dict[str, Any]:
    await _get_campaign_or_404(session, user.tenant_id, campaign_id)
    engine = MetricsEngine(session)
    filters = MetricFilters(
        date_from=date_from,
        date_to=date_to,
        campaign_ids=[campaign_id],
    )
    outbound_preds = engine._outbound_predicates(user.tenant_id, filters)
    conversion_names = await engine._disposition_names_for_category(user.tenant_id, "conversion")

    contacts_expr = func.sum(case((Interaction.answered_at.isnot(None), 1), else_=0))
    rpc_expr = func.sum(case((Interaction.right_party_contact.is_(True), 1), else_=0))
    converted_expr = (
        func.sum(
            case(
                (Interaction.disposition_name.in_(conversion_names), 1),
                else_=0,
            )
        )
        if conversion_names
        else literal(0)
    )

    stmt = (
        select(
            Interaction.agent_id.label("agent_id"),
            func.max(Interaction.agent_name).label("agent_name"),
            func.count(literal(1)).label("total_dials"),
            contacts_expr.label("contacts_reached"),
            rpc_expr.label("right_party_contacts"),
            converted_expr.label("converted_count"),
        )
        .where(*outbound_preds, Interaction.agent_id.isnot(None))
        .group_by(Interaction.agent_id)
        .order_by(func.count(literal(1)).desc())
    )
    stmt = await BUAccessService().apply_bu_filter(stmt, user, Interaction, session)
    rows = (await session.execute(stmt)).all()

    items: List[Dict[str, Any]] = []
    for row in rows:
        total_dials = int(row.total_dials or 0)
        contacts_reached = int(row.contacts_reached or 0)
        right_party_contacts = int(row.right_party_contacts or 0)
        contact_rate = round(contacts_reached / total_dials * 100.0, 1) if total_dials else 0.0
        conversion_rate: Optional[float]
        if not conversion_names or right_party_contacts == 0:
            conversion_rate = None if not conversion_names else 0.0
        else:
            converted = int(row.converted_count or 0)
            conversion_rate = round(converted / right_party_contacts * 100.0, 1)
        items.append(
            {
                "agent_id": str(row.agent_id),
                "agent_name": str(row.agent_name or row.agent_id),
                "total_dials": total_dials,
                "contacts_reached": contacts_reached,
                "contact_rate": contact_rate,
                "right_party_contacts": right_party_contacts,
                "conversion_rate": conversion_rate,
            }
        )
    return {"items": items}


@router.post("")
async def create_campaign(
    body: CampaignCreateRequest,
    user: UserModel = Depends(require_roles("admin")),
    session: AsyncSession = Depends(get_session),
    _tenant=Depends(tenant_required),
) -> Dict[str, Any]:
    campaign = Campaign(
        campaign_id=uuid.uuid4(),
        tenant_id=user.tenant_id,
        connector_id=None,
        external_id=f"manual-{uuid.uuid4()}",
        name=body.name,
        campaign_type=body.campaign_type,
        status=body.status,
        start_date=body.start_date,
        end_date=body.end_date,
        target_list_size=body.target_list_size,
        dial_mode=body.dial_mode,
        caller_id=body.caller_id,
        settings=body.settings or {},
    )
    session.add(campaign)
    await session.commit()
    await session.refresh(campaign)
    return _campaign_dict(campaign)


@router.put("/{campaign_id}")
async def update_campaign(
    campaign_id: str,
    body: CampaignUpdateRequest,
    user: UserModel = Depends(require_roles("admin")),
    session: AsyncSession = Depends(get_session),
    _tenant=Depends(tenant_required),
) -> Dict[str, Any]:
    campaign = await _get_campaign_or_404(session, user.tenant_id, campaign_id)
    if body.name is not None:
        campaign.name = body.name
    if body.status is not None:
        campaign.status = body.status
    if body.end_date is not None:
        campaign.end_date = body.end_date
    if body.target_list_size is not None:
        campaign.target_list_size = body.target_list_size
    if body.dial_mode is not None:
        campaign.dial_mode = body.dial_mode
    if body.caller_id is not None:
        campaign.caller_id = body.caller_id
    if body.settings is not None:
        campaign.settings = body.settings
    await session.commit()
    await session.refresh(campaign)
    return _campaign_dict(campaign)
