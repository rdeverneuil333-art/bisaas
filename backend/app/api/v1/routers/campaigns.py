from __future__ import annotations

import base64
import json
from datetime import date, datetime
import uuid
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import and_, case, func, literal, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.metrics.definitions import live_contact_condition
from app.core.security import require_roles
from app.db.models import Campaign, CampaignContact, Interaction, User as UserModel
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


class CampaignContactCreateRequest(BaseModel):
    phone_number: str
    first_name: Optional[str] = None
    last_name: Optional[str] = None
    external_id: Optional[str] = None
    custom_fields: Optional[dict[str, Any]] = None


class CampaignContactUpdateRequest(BaseModel):
    status: Optional[str] = None
    next_attempt_at: Optional[datetime] = None
    custom_fields: Optional[dict[str, Any]] = None


class CampaignContactImportItem(BaseModel):
    phone_number: str
    first_name: Optional[str] = None
    last_name: Optional[str] = None
    external_id: Optional[str] = None
    custom_fields: Optional[dict[str, Any]] = None


class CampaignContactImportRequest(BaseModel):
    contacts: List[CampaignContactImportItem] = Field(default_factory=list)


CONTACT_STATUSES = frozenset({"pending", "dialling", "contacted", "dnc", "exhausted"})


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


def _contact_dict(contact: CampaignContact) -> Dict[str, Any]:
    return {
        "contact_id": str(contact.contact_id),
        "tenant_id": str(contact.tenant_id),
        "campaign_id": str(contact.campaign_id),
        "external_id": contact.external_id,
        "phone_number": contact.phone_number,
        "first_name": contact.first_name,
        "last_name": contact.last_name,
        "status": contact.status,
        "attempt_count": contact.attempt_count,
        "last_attempt_at": contact.last_attempt_at.isoformat() if contact.last_attempt_at else None,
        "next_attempt_at": contact.next_attempt_at.isoformat() if contact.next_attempt_at else None,
        "custom_fields": contact.custom_fields or {},
        "created_at": contact.created_at.isoformat() if contact.created_at else None,
    }


def _encode_contact_cursor(created_at: datetime, contact_id: uuid.UUID) -> str:
    payload = {"created_at": created_at.isoformat(), "contact_id": str(contact_id)}
    raw = json.dumps(payload).encode("utf-8")
    return base64.urlsafe_b64encode(raw).decode("utf-8")


def _decode_contact_cursor(cursor: str) -> Dict[str, Any]:
    raw = base64.urlsafe_b64decode(cursor.encode("utf-8")).decode("utf-8")
    return json.loads(raw)


async def _get_contact_or_404(
    session: AsyncSession,
    tenant_id: uuid.UUID,
    campaign_id: uuid.UUID,
    contact_id: str,
) -> CampaignContact:
    cid = uuid.UUID(contact_id)
    row = await session.execute(
        select(CampaignContact).where(
            CampaignContact.tenant_id == tenant_id,
            CampaignContact.campaign_id == campaign_id,
            CampaignContact.contact_id == cid,
        )
    )
    contact = row.scalar_one_or_none()
    if contact is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Contact not found")
    return contact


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
        # Every overview figure covers the campaigns listed (same status filter as the table): manual
        # dials and other non-campaign outbound calls are excluded. No campaigns listed means no data.
        listed_ids = [str(c.campaign_id) for c in campaigns]
        if listed_ids:
            base_filters = MetricFilters(date_from=date_from, date_to=date_to, campaign_ids=listed_ids)
            overview = await _compute_metrics(
                session, user.tenant_id, base_filters, user, OVERVIEW_METRIC_NAMES
            )
        else:
            overview = {name: None for name in OVERVIEW_METRIC_NAMES}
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

    # Live answers only: voicemail is not a contact.
    contacts_expr = func.sum(case((live_contact_condition(), 1), else_=0))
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


@router.get("/{campaign_id}/contacts")
async def list_campaign_contacts(
    campaign_id: str,
    status: Optional[str] = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    cursor: Optional[str] = Query(default=None),
    user: UserModel = Depends(require_roles("admin", "supervisor", "analyst")),
    session: AsyncSession = Depends(get_session),
    _tenant=Depends(tenant_required),
) -> Dict[str, Any]:
    campaign = await _get_campaign_or_404(session, user.tenant_id, campaign_id)
    preds = [
        CampaignContact.campaign_id == campaign.campaign_id,
        CampaignContact.tenant_id == user.tenant_id,
    ]
    if status is not None:
        preds.append(CampaignContact.status == status)

    if cursor:
        decoded = _decode_contact_cursor(cursor)
        created_at_raw = datetime.fromisoformat(decoded["created_at"])
        contact_id_raw = uuid.UUID(decoded["contact_id"])
        preds.append(
            or_(
                CampaignContact.created_at < created_at_raw,
                and_(
                    CampaignContact.created_at == created_at_raw,
                    CampaignContact.contact_id < contact_id_raw,
                ),
            )
        )

    stmt = (
        select(CampaignContact)
        .where(*preds)
        .order_by(CampaignContact.created_at.desc(), CampaignContact.contact_id.desc())
        .limit(limit + 1)
    )
    rows = (await session.execute(stmt)).scalars().all()

    next_cursor = None
    has_more = len(rows) > limit
    if has_more:
        rows = rows[:limit]
        last = rows[-1]
        next_cursor = _encode_contact_cursor(last.created_at, last.contact_id)

    return {
        "items": [_contact_dict(row) for row in rows],
        "next_cursor": next_cursor,
        "has_more": has_more,
    }


@router.post("/{campaign_id}/contacts")
async def create_campaign_contact(
    campaign_id: str,
    body: CampaignContactCreateRequest,
    user: UserModel = Depends(require_roles("admin")),
    session: AsyncSession = Depends(get_session),
    _tenant=Depends(tenant_required),
) -> Dict[str, Any]:
    campaign = await _get_campaign_or_404(session, user.tenant_id, campaign_id)
    contact = CampaignContact(
        contact_id=uuid.uuid4(),
        tenant_id=user.tenant_id,
        campaign_id=campaign.campaign_id,
        external_id=body.external_id,
        phone_number=body.phone_number,
        first_name=body.first_name,
        last_name=body.last_name,
        custom_fields=body.custom_fields,
    )
    session.add(contact)
    await session.commit()
    await session.refresh(contact)
    return _contact_dict(contact)


@router.post("/{campaign_id}/contacts/import")
async def import_campaign_contacts(
    campaign_id: str,
    body: CampaignContactImportRequest,
    user: UserModel = Depends(require_roles("admin")),
    session: AsyncSession = Depends(get_session),
    _tenant=Depends(tenant_required),
) -> Dict[str, int]:
    from sqlalchemy.dialects.postgresql import insert as pg_insert

    campaign = await _get_campaign_or_404(session, user.tenant_id, campaign_id)
    if len(body.contacts) > 1000:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Maximum 1000 contacts per import request",
        )

    seen_phones: set[str] = set()
    rows: List[Dict[str, Any]] = []
    skipped_in_request = 0
    for item in body.contacts:
        phone = item.phone_number.strip()
        if not phone or phone in seen_phones:
            skipped_in_request += 1
            continue
        seen_phones.add(phone)
        rows.append(
            {
                "contact_id": uuid.uuid4(),
                "tenant_id": user.tenant_id,
                "campaign_id": campaign.campaign_id,
                "external_id": item.external_id,
                "phone_number": phone,
                "first_name": item.first_name,
                "last_name": item.last_name,
                "custom_fields": item.custom_fields,
                "status": "pending",
                "attempt_count": 0,
            }
        )

    if not rows:
        return {"imported": 0, "skipped": skipped_in_request}

    dialect = session.bind.dialect.name
    if dialect == "postgresql":
        stmt = pg_insert(CampaignContact).values(rows)
        stmt = stmt.on_conflict_do_nothing(constraint="uq_campaign_contacts_campaign_phone")
        result = await session.execute(stmt)
        await session.commit()
        imported = int(result.rowcount or 0)
        skipped = skipped_in_request + (len(rows) - imported)
        return {"imported": imported, "skipped": skipped}

    existing_rows = await session.execute(
        select(CampaignContact.phone_number).where(
            CampaignContact.campaign_id == campaign.campaign_id,
            CampaignContact.phone_number.in_([row["phone_number"] for row in rows]),
        )
    )
    existing_phones = set(existing_rows.scalars().all())
    to_insert = [row for row in rows if row["phone_number"] not in existing_phones]
    skipped = skipped_in_request + (len(rows) - len(to_insert))
    for row in to_insert:
        session.add(CampaignContact(**row))
    await session.commit()
    return {"imported": len(to_insert), "skipped": skipped}


@router.put("/{campaign_id}/contacts/{contact_id}")
async def update_campaign_contact(
    campaign_id: str,
    contact_id: str,
    body: CampaignContactUpdateRequest,
    user: UserModel = Depends(require_roles("admin")),
    session: AsyncSession = Depends(get_session),
    _tenant=Depends(tenant_required),
) -> Dict[str, Any]:
    campaign = await _get_campaign_or_404(session, user.tenant_id, campaign_id)
    contact = await _get_contact_or_404(session, user.tenant_id, campaign.campaign_id, contact_id)

    if body.status is not None:
        if body.status not in CONTACT_STATUSES:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"status must be one of: {', '.join(sorted(CONTACT_STATUSES))}",
            )
        contact.status = body.status
    if body.next_attempt_at is not None:
        contact.next_attempt_at = body.next_attempt_at
    if body.custom_fields is not None:
        contact.custom_fields = body.custom_fields

    await session.commit()
    await session.refresh(contact)
    return _contact_dict(contact)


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
