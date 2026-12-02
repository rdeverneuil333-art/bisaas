"""Re-derive stored Amazon Connect interactions from their raw contact records.

Run once after the metric audit fixes (migration 0012): rows saved before it carry the old
semantics (abandoned = customer hung up, answered = reached the IVR, transfers counted as
outbound). Each row's raw_payload is passed through the current normaliser and saved again.
Rows whose stored payload is a progress event (ContactInitiated/ContactConnected), and
simulated rows written directly, cannot be re-derived and are counted as skipped.
"""
from __future__ import annotations

import dataclasses
import logging
import uuid
from dataclasses import dataclass
from typing import Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Connector, Interaction
from connectors.amazon_connect import PROGRESS_EVENTS, AmazonConnectConnector

logger = logging.getLogger("ccaas.analytics.reprocess")


@dataclass
class ReprocessResult:
    updated: int = 0
    skipped: int = 0
    failed: int = 0


async def reprocess_amazon_connect(session: AsyncSession, tenant_id: Optional[uuid.UUID] = None) -> ReprocessResult:
    result = ReprocessResult()
    connectors_stmt = select(Connector).where(Connector.platform == "amazon_connect")
    if tenant_id is not None:
        connectors_stmt = connectors_stmt.where(Connector.tenant_id == tenant_id)
    for connector in (await session.execute(connectors_stmt)).scalars().all():
        ac = AmazonConnectConnector(
            connector_id=connector.connector_id,
            tenant_id=connector.tenant_id,
            credentials={},
            settings=dict(connector.settings or {}),
        )
        rows = (
            await session.execute(
                select(Interaction)
                .where(Interaction.connector_id == connector.connector_id)
                .order_by(Interaction.started_at.asc().nulls_last())
            )
        ).scalars().all()
        for row in rows:
            raw = dict(row.raw_payload or {})
            try:
                if raw.get("source") == "describe_contact":
                    normalised = ac.normalise_describe_contact(raw.get("contact") or {})
                    # The stored row already has the username and queue ARN that backfill looked up.
                    normalised = dataclasses.replace(
                        normalised,
                        agent_id=row.agent_id,
                        agent_name=row.agent_name,
                        queue_id=row.queue_id,
                        queue_name=row.queue_name,
                    )
                elif raw.get("payload") or raw.get("contact") or raw.get("ContactId"):
                    if str(raw.get("event") or "") in PROGRESS_EVENTS:
                        result.skipped += 1
                        continue
                    normalised = ac.normalise_interaction(raw)
                else:
                    result.skipped += 1
                    continue
                if normalised.ignored:
                    await session.delete(row)
                    result.updated += 1
                    continue
                async with session.begin_nested():
                    await ac.save_interaction(session, normalised)
                result.updated += 1
            except Exception:
                logger.exception("Could not reprocess interaction %s", row.interaction_id)
                result.failed += 1
    await session.flush()
    return result
