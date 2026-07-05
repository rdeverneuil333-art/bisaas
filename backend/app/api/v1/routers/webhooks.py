from __future__ import annotations

import asyncio
import uuid
from typing import Any, Dict

from fastapi import APIRouter, HTTPException, Request, status
from sqlalchemy import select, delete

from app.core.config import get_settings
from app.db.models import Connector as ConnectorModel
from app.db.models import MetricsCache
from app.db.session import create_engine_from_settings, create_session_factory
from app.services.crypto.fernet import decrypt_json
from app.services.webhook_recompute import recompute_tenant_live

from connectors.aircall import AircallConnector
from connectors.amazon_connect import AmazonConnectConnector
from app.services.metrics_engine import MetricFilters

router = APIRouter(prefix="/webhooks", tags=["webhooks"])


def _decrypt_connector_credentials(credentials_value: Any) -> Dict[str, Any]:
    # We store encrypted connector credentials in connectors.credentials as JSONB.
    # Supported shapes:
    # - {"encrypted": "<fernet_token>"}
    # - "<fernet_token>" (if someone stored raw string)
    # - already-decrypted dict (v1 dev / migration)
    if isinstance(credentials_value, dict):
        if "encrypted" in credentials_value and isinstance(credentials_value["encrypted"], str):
            return decrypt_json(credentials_value["encrypted"])
        # Might already be decrypted.
        return credentials_value
    if isinstance(credentials_value, str):
        return decrypt_json(credentials_value)
    return {}


async def _load_connector(connector_id: uuid.UUID) -> ConnectorModel:
    settings = get_settings()
    engine = create_engine_from_settings(settings)
    session_factory = create_session_factory(engine)
    async with session_factory() as session:
        stmt = select(ConnectorModel).where(ConnectorModel.connector_id == connector_id)
        row = await session.execute(stmt)
        connector = row.scalar_one_or_none()
        if connector is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Connector not found")
        return connector


@router.post("/aircall/{connector_id}")
async def aircall_webhook(connector_id: str, request: Request) -> dict:
    connector_uuid = uuid.UUID(connector_id)
    connector_model = await _load_connector(connector_uuid)

    signature = request.headers.get("X-Aircall-Signature")
    if not signature:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Missing Aircall signature")

    body_bytes = await request.body()
    if not connector_model.credentials:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Missing connector credentials")

    decrypted_credentials = _decrypt_connector_credentials(connector_model.credentials)
    connector = AircallConnector(
        connector_id=connector_model.connector_id,
        tenant_id=connector_model.tenant_id,
        credentials=decrypted_credentials,
        settings={**(connector_model.settings or {}), "webhook_secret": connector_model.webhook_secret},
    )

    if not connector.verify_webhook_signature(body_bytes, signature):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid webhook signature")

    payload = await request.json()
    interaction = connector.normalise_interaction(payload)
    event_type = (payload.get("event") or payload.get("event_type") or payload.get("type") or "").strip()

    settings = get_settings()
    engine = create_engine_from_settings(settings)
    session_factory = create_session_factory(engine)
    async with session_factory() as session:
        interaction_id = await connector.save_interaction(session, interaction)
        await session.commit()

    # Non-blocking recompute + publish.
    new_interaction_payload = None
    if event_type == "call.ended":
        new_interaction_payload = {
            "interaction_id": str(interaction_id),
            "agent_name": interaction.agent_name,
            "queue_name": interaction.queue_name,
            "channel": interaction.channel,
            "direction": interaction.direction,
            "duration_seconds": interaction.duration_seconds,
            "abandoned": interaction.abandoned,
            "started_at": interaction.started_at.isoformat() if interaction.started_at else None,
        }
    asyncio.create_task(recompute_tenant_live(connector_model.tenant_id, new_interaction=new_interaction_payload))
    return {"status": "ok"}


@router.post("/amazon_connect/{connector_id}")
async def amazon_connect_webhook(connector_id: str, request: Request) -> dict:
    connector_uuid = uuid.UUID(connector_id)
    connector_model = await _load_connector(connector_uuid)

    # Amazon Connect signature headers can vary; accept common names.
    signature = (
        request.headers.get("X-Amazon-Signature")
        or request.headers.get("X-Signature")
        or request.headers.get("X-Webhook-Signature")
    )
    if not signature:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Missing webhook signature")

    body_bytes = await request.body()
    decrypted_credentials = _decrypt_connector_credentials(connector_model.credentials)
    connector = AmazonConnectConnector(
        connector_id=connector_model.connector_id,
        tenant_id=connector_model.tenant_id,
        credentials=decrypted_credentials,
        settings={**(connector_model.settings or {}), "webhook_secret": connector_model.webhook_secret},
    )

    if not connector.verify_webhook_signature(body_bytes, signature):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid webhook signature")

    payload = await request.json()
    interaction = connector.normalise_interaction(payload)
    event_type = (payload.get("event") or payload.get("event_type") or payload.get("type") or "").strip()

    settings = get_settings()
    engine = create_engine_from_settings(settings)
    session_factory = create_session_factory(engine)
    async with session_factory() as session:
        interaction_id = await connector.save_interaction(session, interaction)
        await session.commit()

    new_interaction_payload = None
    if event_type == "ContactDisconnected":
        new_interaction_payload = {
            "interaction_id": str(interaction_id),
            "agent_name": interaction.agent_name,
            "queue_name": interaction.queue_name,
            "channel": interaction.channel,
            "direction": interaction.direction,
            "duration_seconds": interaction.duration_seconds,
            "abandoned": interaction.abandoned,
            "started_at": interaction.started_at.isoformat() if interaction.started_at else None,
        }
    asyncio.create_task(recompute_tenant_live(connector_model.tenant_id, new_interaction=new_interaction_payload))
    return {"status": "ok"}

