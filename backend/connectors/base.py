from __future__ import annotations

import abc
import datetime as dt
import hashlib
import hmac
import json
import uuid
from dataclasses import dataclass
from typing import Any, Dict, Mapping, Optional

from sqlalchemy import delete, func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert

from app.db.models import Agent, Disposition, Interaction, MetricsCache, Queue, Tenant


# Interaction columns that are NOT NULL: used for a new row when an event does not know them.
_NOT_NULL_DEFAULTS: Dict[str, Any] = {
    "transfer_count": 0,
    "transferred": False,
    "abandoned": False,
    "voicemail": False,
    "is_transfer_leg": False,
    "handed_off": False,
    "tags": [],
    "raw_payload": {},
}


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
    if isinstance(value, str):
        # ISO 8601, as in Amazon Connect contact records ("2026-12-01T09:00:00Z").
        parsed = dt.datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
        return parsed if parsed.tzinfo else parsed.replace(tzinfo=dt.timezone.utc)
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
    # None = unknown (a progress event): the stored value is kept.
    transfer_count: Optional[int] = 0
    transferred: Optional[bool] = False
    abandoned: Optional[bool] = False
    voicemail: Optional[bool] = False
    recording_url: Optional[str] = None
    tags: Dict[str, Any] | list[Any] | None = None
    csat_score: Optional[float] = None
    nps_score: Optional[int] = None
    resolution_status: Optional[str] = None
    disposition_name: Optional[str] = None
    fcr: Optional[bool] = None
    repeat_contact: Optional[bool] = None
    raw_payload: Mapping[str, Any] | None = None
    # Contact chain (Amazon Connect InitiationMethod, InitialContactId, PreviousContactId).
    initiation_method: Optional[str] = None
    initial_contact_id: Optional[str] = None
    previous_contact_id: Optional[str] = None
    # A transfer, queue transfer or callback contact continuing an earlier contact of the same customer.
    is_transfer_leg: bool = False
    # The contact continued in another contact (NextContactId), so it ended without being abandoned.
    handed_off: Optional[bool] = None
    disconnect_reason: Optional[str] = None
    # Outbound dial outcome (app/metrics/dial_outcome.py); None = unknown, the stored value is kept.
    dial_outcome: Optional[str] = None
    # Source LastUpdateTimestamp: an older copy of a contact record never overwrites a newer one.
    source_updated_at: Optional[dt.datetime] = None
    # Not stored. is_final=False for progress events; ignored=True for contacts that are not
    # customer contacts (supervisor monitoring); direction_known=False when the direction must
    # come from the initial contact.
    is_final: bool = True
    ignored: bool = False
    direction_known: bool = True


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

    async def save_interaction(self, db: AsyncSession, interaction: NormalisedInteraction) -> Optional[uuid.UUID]:
        """Upsert one contact. Returns its interaction_id, or None for an ignored contact.

        Values the event does not know (None) keep what is stored, so out-of-order or partial
        events cannot erase final data. A copy older than the stored one (source LastUpdateTimestamp)
        changes nothing. Contact chains (transfers) are reconciled after the write.
        """
        if interaction.ignored:
            return None
        tags_value: Any = interaction.tags if interaction.tags is not None else []
        raw_value: Any = dict(interaction.raw_payload or {})

        direction = interaction.direction
        if not interaction.direction_known:
            direction = await self._initial_contact_direction(db, interaction) or direction

        data = {
            "tenant_id": interaction.tenant_id,
            "connector_id": interaction.connector_id,
            "external_id": interaction.external_id,
            "platform": interaction.platform,
            "direction": direction,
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
            "initiation_method": interaction.initiation_method,
            "initial_contact_id": interaction.initial_contact_id,
            "previous_contact_id": interaction.previous_contact_id,
            "is_transfer_leg": interaction.is_transfer_leg,
            "handed_off": interaction.handed_off,
            "disconnect_reason": interaction.disconnect_reason,
            "dial_outcome": interaction.dial_outcome,
            "source_updated_at": interaction.source_updated_at,
        }

        # Unknown values (None) keep the stored value on update; a new row needs the column defaults.
        unknown = {key for key, value in data.items() if value is None}
        if not interaction.is_final:
            unknown.add("raw_payload")  # keep the full contact record, not a progress event
        if not interaction.direction_known:
            unknown.add("direction")
        insert_data = dict(data)
        for key, default in _NOT_NULL_DEFAULTS.items():
            if insert_data.get(key) is None:
                insert_data[key] = default

        dialect = db.bind.dialect.name
        if dialect == "postgresql":
            ins = pg_insert(Interaction).values(**insert_data)
        else:
            ins = sqlite_insert(Interaction).values(**insert_data)

        index_elements = ["tenant_id", "external_id", "platform"]
        table = Interaction.__table__
        set_ = {
            key: (table.c[key] if key in unknown else getattr(ins.excluded, key))
            for key in insert_data
            if key not in index_elements
        }
        newer_or_unversioned = or_(
            table.c.source_updated_at.is_(None),
            ins.excluded.source_updated_at.is_(None),
            ins.excluded.source_updated_at >= table.c.source_updated_at,
        )
        stmt = ins.on_conflict_do_update(index_elements=index_elements, set_=set_, where=newer_or_unversioned)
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

        await self._reconcile_contact_chain(db, interaction, direction)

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

    async def _initial_contact_direction(self, db: AsyncSession, interaction: NormalisedInteraction) -> Optional[str]:
        """Direction of the contact a transfer or callback contact continues, if stored."""
        for parent in (interaction.initial_contact_id, interaction.previous_contact_id):
            if not parent:
                continue
            row = await db.execute(
                select(Interaction.direction).where(
                    Interaction.tenant_id == interaction.tenant_id,
                    Interaction.platform == interaction.platform,
                    Interaction.external_id == parent,
                )
            )
            value = row.scalar_one_or_none()
            if value:
                return value
        return None

    async def _reconcile_contact_chain(self, db: AsyncSession, interaction: NormalisedInteraction, direction: str) -> None:
        """Keep transfer flags and directions consistent across a contact chain, whatever the arrival order.

        - A contact is transferred when a TRANSFER contact names it as PreviousContactId.
        - The initial contact's transfer_count = number of TRANSFER contacts in its chain.
        - Transfer and callback contacts take the initial contact's direction.
        """
        tenant = Interaction.tenant_id == interaction.tenant_id
        platform = Interaction.platform == interaction.platform
        me = interaction.external_id
        root = interaction.initial_contact_id or me
        is_transfer = Interaction.initiation_method == "TRANSFER"

        if interaction.initiation_method == "TRANSFER" and interaction.previous_contact_id:
            await db.execute(
                update(Interaction)
                .where(tenant, platform, Interaction.external_id == interaction.previous_contact_id)
                .values(transferred=True)
                .execution_options(synchronize_session=False)
            )
        child_transfer = await db.execute(
            select(func.count()).where(tenant, platform, is_transfer, Interaction.previous_contact_id == me)
        )
        if child_transfer.scalar_one():
            await db.execute(
                update(Interaction)
                .where(tenant, platform, Interaction.external_id == me)
                .values(transferred=True)
                .execution_options(synchronize_session=False)
            )
        transfers = (
            await db.execute(select(func.count()).where(tenant, platform, is_transfer, Interaction.initial_contact_id == root))
        ).scalar_one()
        if transfers:
            await db.execute(
                update(Interaction)
                .where(tenant, platform, Interaction.external_id == root, Interaction.is_transfer_leg.is_(False))
                .values(transfer_count=transfers)
                .execution_options(synchronize_session=False)
            )
        if interaction.direction_known and not interaction.is_transfer_leg:
            await db.execute(
                update(Interaction)
                .where(
                    tenant,
                    platform,
                    Interaction.initial_contact_id == me,
                    Interaction.is_transfer_leg.is_(True),
                    Interaction.direction != direction,
                )
                .values(direction=direction)
                .execution_options(synchronize_session=False)
            )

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

