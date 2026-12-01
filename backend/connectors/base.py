from __future__ import annotations

import abc
import datetime as dt
import hashlib
import hmac
import json
import uuid
from dataclasses import dataclass
from typing import Any, Dict, Mapping, Optional

from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert

from app.db.models import Agent, Disposition, Interaction, MetricsCache, Queue, Tenant


def _to_datetime(value: Any) -> Optional[dt.datetime]:
    if value is None:
        return None
    if isinstance(value, dt.datetime):
        return value
    # Heuristic: treat large ints as Unix ms, otherwise seconds.
    if isinstance(value, (int, float)):
        v = int(value)
        if v > 1_000_000_000_000:  # ~2001 in ms
            v = v // 1000
        return dt.datetime.fromtimestamp(v, tz=dt.timezone.utc)
    raise TypeError(f"Unsupported timestamp type: {type(value)}")


@dataclass(frozen=True)
class NormalisedInteraction:
    tenant_id: uuid.UUID
    connector_id: uuid.UUID
    external_id: str
    platform: str
    direction: str  # inbound|outbound
    channel: str  # voice|chat|email|sms
    agent_id: Optional[str] = None
    agent_name: Optional[str] = None
    queue_id: Optional[str] = None
    queue_name: Optional[str] = None
    team_id: Optional[str] = None
    team_name: Optional[str] = None
    started_at: Optional[dt.datetime] = None
    ended_at: Optional[dt.datetime] = None
    answered_at: Optional[dt.datetime] = None
    duration_seconds: Optional[int] = None
    talk_time_seconds: Optional[int] = None
    hold_time_seconds: Optional[int] = None
    queue_time_seconds: Optional[int] = None
    wrap_time_seconds: Optional[int] = None
    ring_time_seconds: Optional[int] = None
    transfer_count: int = 0
    transferred: bool = False
    abandoned: bool = False
    voicemail: bool = False
    recording_url: Optional[str] = None
    tags: Dict[str, Any] | list[Any] | None = None
    csat_score: Optional[float] = None
    nps_score: Optional[int] = None
    resolution_status: Optional[str] = None
    disposition_name: Optional[str] = None
    fcr: Optional[bool] = None
    repeat_contact: Optional[bool] = None
    raw_payload: Mapping[str, Any] | None = None


@dataclass(frozen=True)
class NormalisedAgent:
    tenant_id: uuid.UUID
    connector_id: uuid.UUID
    external_id: str
    agent_id: Optional[str] = None
    name: Optional[str] = None
    email: Optional[str] = None
    team_id: Optional[str] = None
    team_name: Optional[str] = None
    is_active: bool = True
    skills: Dict[str, Any] | None = None


class BaseConnector(abc.ABC):
    def __init__(
        self,
        *,
        connector_id: uuid.UUID,
        tenant_id: uuid.UUID,
        platform: str,
        credentials: Dict[str, Any],
        settings: Dict[str, Any] | None = None,
    ) -> None:
        self.connector_id = connector_id
        self.tenant_id = tenant_id
        self.platform = platform
        self.credentials = credentials
        self.settings = settings or {}

    @abc.abstractmethod
    def normalise_interaction(self, raw: Dict[str, Any]) -> NormalisedInteraction:
        raise NotImplementedError

    @abc.abstractmethod
    def normalise_agent(self, raw: Dict[str, Any]) -> NormalisedAgent:
        raise NotImplementedError

    @abc.abstractmethod
    def verify_webhook_signature(self, payload: bytes, signature: str) -> bool:
        raise NotImplementedError

    async def save_interaction(self, db: AsyncSession, interaction: NormalisedInteraction) -> uuid.UUID:
        tags_value: Any = interaction.tags if interaction.tags is not None else []
        raw_value: Any = dict(interaction.raw_payload or {})

        data = {
            "tenant_id": interaction.tenant_id,
            "connector_id": interaction.connector_id,
            "external_id": interaction.external_id,
            "platform": interaction.platform,
            "direction": interaction.direction,
            "channel": interaction.channel,
            "agent_id": interaction.agent_id,
            "agent_name": interaction.agent_name,
            "queue_id": interaction.queue_id,
            "queue_name": interaction.queue_name,
            "team_id": interaction.team_id,
            "team_name": interaction.team_name,
            "started_at": interaction.started_at,
            "ended_at": interaction.ended_at,
            "answered_at": interaction.answered_at,
            "duration_seconds": interaction.duration_seconds,
            "talk_time_seconds": interaction.talk_time_seconds,
            "hold_time_seconds": interaction.hold_time_seconds,
            "queue_time_seconds": interaction.queue_time_seconds,
            "wrap_time_seconds": interaction.wrap_time_seconds,
            "ring_time_seconds": interaction.ring_time_seconds,
            "transfer_count": interaction.transfer_count,
            "transferred": interaction.transferred,
            "abandoned": interaction.abandoned,
            "voicemail": interaction.voicemail,
            "recording_url": interaction.recording_url,
            "tags": tags_value,
            "csat_score": interaction.csat_score,
            "nps_score": interaction.nps_score,
            "resolution_status": interaction.resolution_status,
            "disposition_name": interaction.disposition_name,
            "fcr": interaction.fcr,
            "repeat_contact": interaction.repeat_contact,
            "raw_payload": raw_value,
        }

        dialect = db.bind.dialect.name
        if dialect == "postgresql":
            ins = pg_insert(Interaction).values(**data)
        else:
            ins = sqlite_insert(Interaction).values(**data)

        index_elements = ["tenant_id", "external_id", "platform"]
        # Events for one call can arrive out of order (e.g. call.answered after call.ended), and
        # partial events carry NULL for fields they don't know. Keep the stored value in that case
        # so a late partial event cannot erase final data such as ended_at or duration.
        table = Interaction.__table__
        set_ = {
            key: (
                value
                if key in index_elements or key in ("tags", "raw_payload")
                else func.coalesce(getattr(ins.excluded, key), table.c[key])
            )
            for key, value in data.items()
        }
        stmt = ins.on_conflict_do_update(index_elements=index_elements, set_=set_)
        await db.execute(stmt)

        # Fetch interaction_id (stable identifier for realtime messages).
        row = await db.execute(
            select(Interaction.interaction_id).where(
                Interaction.tenant_id == interaction.tenant_id,
                Interaction.external_id == interaction.external_id,
                Interaction.platform == interaction.platform,
            )
        )
        interaction_id = row.scalar_one()

        if interaction.disposition_name:
            disp_row = await db.execute(
                select(Disposition.disposition_id)
                .where(
                    Disposition.tenant_id == interaction.tenant_id,
                    Disposition.name == interaction.disposition_name,
                    Disposition.is_active.is_(True),
                )
                .limit(1)
            )
            disposition_id = disp_row.scalar_one_or_none()
            if disposition_id is not None:
                await db.execute(
                    update(Interaction)
                    .where(Interaction.interaction_id == interaction_id)
                    .values(disposition_id=disposition_id)
                )

        return interaction_id

    async def sync_agents(self, db: AsyncSession) -> None:
        # Default implementation uses a provider hook for raw data pages.
        async for raw_agent in self._iterate_agents_raw():
            agent = self.normalise_agent(raw_agent)
            await self._upsert_agent(db, agent)

    async def sync_queues(self, db: AsyncSession) -> None:
        async for raw_queue in self._iterate_queues_raw():
            queue = self._normalise_queue(raw_queue)
            await self._upsert_queue(db, queue)

    async def _upsert_agent(self, db: AsyncSession, agent: NormalisedAgent) -> None:
        data = {
            "tenant_id": agent.tenant_id,
            "connector_id": agent.connector_id,
            "external_id": agent.external_id,
            "agent_id": agent.agent_id,
            "name": agent.name,
            "email": agent.email,
            "team_id": agent.team_id,
            "team_name": agent.team_name,
            "is_active": agent.is_active,
            "skills": agent.skills or {},
        }
        dialect = db.bind.dialect.name
        if dialect == "postgresql":
            ins = pg_insert(Agent).values(**data)
        else:
            ins = sqlite_insert(Agent).values(**data)
        # PK is (tenant_id, external_id, connector_id)
        stmt = ins.on_conflict_do_update(
            index_elements=["tenant_id", "external_id", "connector_id"],
            set_=data,
        )
        await db.execute(stmt)

    async def _upsert_queue(self, db: AsyncSession, queue: dict[str, Any]) -> None:
        data = dict(queue)
        tenant_id = data["tenant_id"]
        external_id = data["external_id"]
        connector_id = data["connector_id"]

        existing = (
            await db.execute(
                select(Queue).where(
                    Queue.tenant_id == tenant_id,
                    Queue.external_id == external_id,
                    Queue.connector_id == connector_id,
                )
            )
        ).scalar_one_or_none()

        if existing is not None:
            await db.execute(
                update(Queue)
                .where(
                    Queue.tenant_id == tenant_id,
                    Queue.external_id == external_id,
                    Queue.connector_id == connector_id,
                )
                .values(
                    queue_id=data.get("queue_id", existing.queue_id),
                    name=data.get("name", existing.name),
                    channel=data.get("channel", existing.channel),
                    bu_id=data.get("bu_id", existing.bu_id),
                )
            )
            return

        defaults = await self._tenant_sla_defaults(db, tenant_id)
        insert_data = {
            "tenant_id": tenant_id,
            "connector_id": connector_id,
            "external_id": external_id,
            "queue_id": data.get("queue_id", external_id),
            "name": data.get("name"),
            "channel": data.get("channel", "voice"),
            "bu_id": data.get("bu_id"),
            "sla_target_seconds": defaults["sla_target_seconds"],
            "sla_target_percent": defaults["sla_target_percent"],
            "short_abandon_seconds": defaults["short_abandon_seconds"],
        }

        dialect = db.bind.dialect.name
        if dialect == "postgresql":
            ins = pg_insert(Queue).values(**insert_data)
        else:
            ins = sqlite_insert(Queue).values(**insert_data)
        stmt = ins.on_conflict_do_nothing(
            index_elements=["tenant_id", "external_id", "connector_id"],
        )
        await db.execute(stmt)

    async def _tenant_sla_defaults(self, db: AsyncSession, tenant_id: uuid.UUID) -> dict[str, int | float]:
        tenant = await db.get(Tenant, tenant_id)
        raw = (tenant.settings or {}) if tenant else {}
        return {
            "sla_target_seconds": int(raw.get("realtime_sla_seconds") or 20),
            "sla_target_percent": float(raw.get("realtime_sla_percent") or 80.0),
            "short_abandon_seconds": int(raw.get("short_abandon_seconds") or 10),
        }

    def _normalise_queue(self, raw: Dict[str, Any]) -> Dict[str, Any]:
        # Queue normalization: subclasses can override if field mapping differs.
        # Must at least map to schema columns.
        raise NotImplementedError("Queue normalization not implemented for this connector")

    @abc.abstractmethod
    async def _iterate_agents_raw(self):
        raise NotImplementedError

    @abc.abstractmethod
    async def _iterate_queues_raw(self):
        raise NotImplementedError

    async def recompute_metrics_cache_invalidation(self, db: AsyncSession) -> int:
        # Optional helper: used by webhook flow to invalidate all metrics for tenant.
        stmt = MetricsCache.__table__.delete().where(MetricsCache.tenant_id == self.tenant_id)
        res = await db.execute(stmt)
        return getattr(res, "rowcount", 0)

    @staticmethod
    def _constant_time_equal(a: str, b: str) -> bool:
        return hmac.compare_digest(a or "", b or "")

