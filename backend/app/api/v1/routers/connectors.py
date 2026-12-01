from __future__ import annotations

from datetime import datetime
import functools
import uuid as uuidlib
from typing import Any, Dict, Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import require_roles
from app.db.session import get_session

from app.tenancy.context import TenantContext
from app.tenancy.dependencies import tenant_required

router = APIRouter(prefix="/connectors", tags=["connectors"])

# Creating, editing, deactivating, testing and syncing connectors changes tenant-wide
# configuration (credentials, webhook secrets), so it is limited to admins.
_admin_only = [Depends(require_roles("admin"))]


@router.get("")
async def list_connectors(
    tenant: TenantContext = Depends(tenant_required),
    session: AsyncSession = Depends(get_session),
) -> dict:
    from app.db.models import Connector as ConnectorModel

    # Note: we intentionally avoid returning encrypted credentials.
    stmt = select(ConnectorModel).where(ConnectorModel.tenant_id == tenant.tenant_id).order_by(ConnectorModel.created_at.desc())
    row = await session.execute(stmt)
    connectors = row.scalars().all()
    return {
        "items": [
            {
                "connector_id": str(c.connector_id),
                "platform": c.platform,
                "display_name": c.display_name,
                "is_active": c.is_active,
                "sync_status": c.sync_status,
                "last_sync_at": c.last_sync_at.isoformat() if c.last_sync_at else None,
                "settings": c.settings,
            }
            for c in connectors
        ]
    }


class ConnectorCreateRequest(BaseModel):
    platform: Literal["aircall", "amazon_connect", "five9", "zendesk", "freshdesk", "dialpad"]
    display_name: Optional[str] = None
    credentials: Dict[str, Any]
    webhook_secret: Optional[str] = None
    settings: Dict[str, Any] = {}
    is_active: bool = True


class ConnectorUpdateRequest(BaseModel):
    display_name: Optional[str] = None
    webhook_secret: Optional[str] = None
    settings: Optional[Dict[str, Any]] = None
    is_active: Optional[bool] = None


class ConnectorBackfillRequest(BaseModel):
    since: datetime
    until: datetime


def _decrypt_connector_credentials(credentials_value: Any) -> Dict[str, Any]:
    from app.services.crypto.fernet import decrypt_json

    if isinstance(credentials_value, dict):
        if "encrypted" in credentials_value and isinstance(credentials_value["encrypted"], str):
            return decrypt_json(credentials_value["encrypted"])
        return credentials_value
    if isinstance(credentials_value, str):
        return decrypt_json(credentials_value)
    return {}


def _get_connector_instance(platform: str, connector_id: uuidlib.UUID, tenant_id: uuidlib.UUID, credentials: Dict[str, Any], webhook_secret: Optional[str], settings: Dict[str, Any]) -> Any:
    if platform == "aircall":
        from connectors.aircall import AircallConnector

        return AircallConnector(
            connector_id=connector_id,
            tenant_id=tenant_id,
            credentials=credentials,
            settings={**(settings or {}), "webhook_secret": webhook_secret},
        )
    if platform == "amazon_connect":
        from connectors.amazon_connect import AmazonConnectConnector

        return AmazonConnectConnector(
            connector_id=connector_id,
            tenant_id=tenant_id,
            credentials=credentials,
            settings={**(settings or {}), "webhook_secret": webhook_secret},
        )
    raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Unsupported connector platform: {platform}")


@router.post("", dependencies=_admin_only)
async def create_connector(
    body: ConnectorCreateRequest,
    tenant: TenantContext = Depends(tenant_required),
    session: AsyncSession = Depends(get_session),
) -> dict:
    from app.db.models import Connector as ConnectorModel
    from app.services.crypto.fernet import encrypt_json

    connector_id = uuidlib.uuid4()
    encrypted_token = encrypt_json(body.credentials)
    credentials_db = {"encrypted": encrypted_token}

    connector = ConnectorModel(
        connector_id=connector_id,
        tenant_id=tenant.tenant_id,
        platform=body.platform,
        display_name=body.display_name,
        credentials=credentials_db,
        webhook_secret=body.webhook_secret,
        is_active=body.is_active,
        sync_status="not_synced",
        last_sync_at=None,
        settings=body.settings or {},
    )
    session.add(connector)
    await session.commit()

    return {"connector_id": str(connector_id), "platform": body.platform, "display_name": body.display_name}



@router.get("/{connector_id}")
async def get_connector(
    connector_id: str,
    tenant: TenantContext = Depends(tenant_required),
    session: AsyncSession = Depends(get_session),
) -> dict:
    from app.db.models import Connector as ConnectorModel

    connector_uuid = uuidlib.UUID(connector_id)
    stmt = select(ConnectorModel).where(
        ConnectorModel.tenant_id == tenant.tenant_id,
        ConnectorModel.connector_id == connector_uuid,
    )
    row = await session.execute(stmt)
    connector = row.scalar_one_or_none()
    if not connector:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Connector not found")

    # Do not return encrypted credentials.
    return {
        "connector_id": str(connector.connector_id),
        "tenant_id": str(connector.tenant_id),
        "platform": connector.platform,
        "display_name": connector.display_name,
        "webhook_secret_present": bool(connector.webhook_secret),
        "is_active": connector.is_active,
        "sync_status": connector.sync_status,
        "last_sync_at": connector.last_sync_at.isoformat() if connector.last_sync_at else None,
        "settings": connector.settings,
    }


@router.put("/{connector_id}", dependencies=_admin_only)
async def update_connector(
    connector_id: str,
    body: ConnectorUpdateRequest,
    tenant: TenantContext = Depends(tenant_required),
    session: AsyncSession = Depends(get_session),
) -> dict:
    from app.db.models import Connector as ConnectorModel

    connector_uuid = uuidlib.UUID(connector_id)
    stmt = (
        update(ConnectorModel)
        .where(ConnectorModel.tenant_id == tenant.tenant_id, ConnectorModel.connector_id == connector_uuid)
        .values(
            display_name=body.display_name if body.display_name is not None else ConnectorModel.display_name,
            webhook_secret=body.webhook_secret if body.webhook_secret is not None else ConnectorModel.webhook_secret,
            settings=body.settings if body.settings is not None else ConnectorModel.settings,
            is_active=body.is_active if body.is_active is not None else ConnectorModel.is_active,
        )
    )
    await session.execute(stmt)
    await session.commit()
    return {"status": "ok"}


@router.delete("/{connector_id}", dependencies=_admin_only)
async def deactivate_connector(
    connector_id: str,
    tenant: TenantContext = Depends(tenant_required),
    session: AsyncSession = Depends(get_session),
) -> dict:
    from app.db.models import Connector as ConnectorModel

    connector_uuid = uuidlib.UUID(connector_id)
    stmt = (
        update(ConnectorModel)
        .where(ConnectorModel.tenant_id == tenant.tenant_id, ConnectorModel.connector_id == connector_uuid)
        .values(is_active=False)
    )
    await session.execute(stmt)
    await session.commit()
    return {"status": "ok"}


@router.get("/{connector_id}/status")
async def connector_status(
    connector_id: str,
    tenant: TenantContext = Depends(tenant_required),
    session: AsyncSession = Depends(get_session),
) -> dict:
    from app.db.models import Connector as ConnectorModel

    connector_uuid = uuidlib.UUID(connector_id)
    stmt = select(ConnectorModel).where(
        ConnectorModel.tenant_id == tenant.tenant_id,
        ConnectorModel.connector_id == connector_uuid,
    )
    row = await session.execute(stmt)
    connector = row.scalar_one_or_none()
    if not connector:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Connector not found")

    return {
        "connector_id": str(connector.connector_id),
        "platform": connector.platform,
        "last_sync_at": connector.last_sync_at.isoformat() if connector.last_sync_at else None,
        "sync_status": connector.sync_status,
        "is_active": connector.is_active,
    }


@router.post("/{connector_id}/test", dependencies=_admin_only)
async def test_connector_credentials(
    connector_id: str,
    tenant: TenantContext = Depends(tenant_required),
    session: AsyncSession = Depends(get_session),
) -> dict:
    from app.db.models import Connector as ConnectorModel
    import anyio
    import requests

    connector_uuid = uuidlib.UUID(connector_id)
    stmt = select(ConnectorModel).where(
        ConnectorModel.tenant_id == tenant.tenant_id,
        ConnectorModel.connector_id == connector_uuid,
    )
    row = await session.execute(stmt)
    connector = row.scalar_one_or_none()
    if not connector:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Connector not found")

    credentials = _decrypt_connector_credentials(connector.credentials)
    test_connector = _get_connector_instance(
        connector.platform,
        connector.connector_id,
        connector.tenant_id,
        credentials,
        connector.webhook_secret,
        connector.settings or {},
    )

    # Aircall credential check via a small REST request.
    if connector.platform == "aircall":
        api_key = credentials.get("api_key") or ""
        if not api_key:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Missing api_key in connector credentials")
        headers = {"Authorization": f"Bearer {api_key}"}
        resp = await anyio.to_thread.run_sync(
            functools.partial(
                requests.get,
                "https://api.aircall.io/v1/users",
                params={"per_page": 1, "page": 1},
                headers=headers,
                timeout=15,
            )
        )
        if resp.status_code >= 400:
            raise HTTPException(status_code=resp.status_code, detail="Aircall credentials test failed")

    # Amazon Connect test: minimal call to ensure AWS credentials work.
    if connector.platform == "amazon_connect":
        # boto3 client creation + list_users call.
        # We intentionally don't validate deeper fields in the scaffold.
        # (This may fail without AWS network access / credentials.)
        access_key_id = credentials.get("access_key_id") or ""
        secret_access_key = credentials.get("secret_access_key") or ""
        region = credentials.get("region") or "us-east-1"
        instance_id = credentials.get("instance_id") or credentials.get("instanceId")
        if not instance_id:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Missing instance_id/instanceId")
        import boto3

        connect = boto3.client(
            "connect",
            aws_access_key_id=access_key_id,
            aws_secret_access_key=secret_access_key,
            region_name=region,
        )
        await anyio.to_thread.run_sync(functools.partial(connect.list_users, InstanceId=instance_id, MaxResults=5))

    # If we got here, creds are usable.
    return {"status": "ok", "platform": connector.platform}


@router.post("/{connector_id}/sync", dependencies=_admin_only)
async def sync_connector_agents_queues(
    connector_id: str,
    tenant: TenantContext = Depends(tenant_required),
    session: AsyncSession = Depends(get_session),
) -> dict:
    from app.db.models import Connector as ConnectorModel
    import uuid as uuidlib_local
    from sqlalchemy import update as sql_update
    from datetime import datetime, timezone

    connector_uuid = uuidlib.UUID(connector_id)
    row = await session.execute(
        select(ConnectorModel).where(
            ConnectorModel.tenant_id == tenant.tenant_id,
            ConnectorModel.connector_id == connector_uuid,
        )
    )
    connector = row.scalar_one_or_none()
    if not connector:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Connector not found")
    if not connector.is_active:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Connector is inactive")

    credentials = _decrypt_connector_credentials(connector.credentials)
    c = _get_connector_instance(
        connector.platform,
        connector.connector_id,
        connector.tenant_id,
        credentials,
        connector.webhook_secret,
        connector.settings or {},
    )

    try:
        await c.sync_agents(session)
        await c.sync_queues(session)
        await session.commit()
        await session.execute(
            sql_update(ConnectorModel)
            .where(ConnectorModel.tenant_id == tenant.tenant_id, ConnectorModel.connector_id == connector_uuid)
            .values(last_sync_at=datetime.now(timezone.utc), sync_status="ok")
        )
        await session.commit()
        return {"status": "ok"}
    except Exception as e:
        await session.execute(
            sql_update(ConnectorModel)
            .where(ConnectorModel.tenant_id == tenant.tenant_id, ConnectorModel.connector_id == connector_uuid)
            .values(last_sync_at=datetime.now(timezone.utc), sync_status=f"error: {e}")
        )
        await session.commit()
        raise HTTPException(status_code=500, detail="Connector sync failed")


@router.post("/{connector_id}/backfill", dependencies=_admin_only)
async def backfill_connector_history(
    connector_id: str,
    body: ConnectorBackfillRequest,
    tenant: TenantContext = Depends(tenant_required),
    session: AsyncSession = Depends(get_session),
) -> dict:
    from app.db.models import Connector as ConnectorModel
    from datetime import datetime, timezone
    from sqlalchemy import update as sql_update

    connector_uuid = uuidlib.UUID(connector_id)
    row = await session.execute(
        select(ConnectorModel).where(
            ConnectorModel.tenant_id == tenant.tenant_id,
            ConnectorModel.connector_id == connector_uuid,
        )
    )
    connector = row.scalar_one_or_none()
    if not connector:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Connector not found")

    credentials = _decrypt_connector_credentials(connector.credentials)
    c = _get_connector_instance(
        connector.platform,
        connector.connector_id,
        connector.tenant_id,
        credentials,
        connector.webhook_secret,
        connector.settings or {},
    )

    if not hasattr(c, "backfill"):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Backfill not supported for this connector")

    try:
        processed = await c.backfill(session, since=body.since, until=body.until)  # type: ignore[attr-defined]
        await session.commit()
        await session.execute(
            sql_update(ConnectorModel)
            .where(ConnectorModel.tenant_id == tenant.tenant_id, ConnectorModel.connector_id == connector_uuid)
            .values(last_sync_at=datetime.now(timezone.utc), sync_status="ok")
        )
        await session.commit()
        response: dict = {"status": "ok"}
        if isinstance(processed, int):
            response["processed"] = processed
        return response
    except Exception as e:
        await session.execute(
            sql_update(ConnectorModel)
            .where(ConnectorModel.tenant_id == tenant.tenant_id, ConnectorModel.connector_id == connector_uuid)
            .values(last_sync_at=datetime.now(timezone.utc), sync_status=f"error: {e}")
        )
        await session.commit()
        raise HTTPException(status_code=500, detail="Backfill failed")


