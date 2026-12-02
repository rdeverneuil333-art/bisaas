from __future__ import annotations

import asyncio
import logging
import random
import uuid
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import select

from app.core.config import get_settings
from app.db.models import Agent, Connector, Disposition, Interaction, Queue, Tenant
from app.db.session import create_engine_from_settings, create_session_factory
from app.services.webhook_recompute import recompute_tenant_live

logger = logging.getLogger(__name__)

CAMPAIGN_ID = uuid.UUID("00000000-0000-0000-0000-000000000003")

OUTBOUND_TEAMS = frozenset({"Collections", "Retentions"})
SIM_MIN_WALL_CLOCK = 2.0
SIM_MAX_WALL_CLOCK = 15.0

TEAM_QUEUE_NAMES = {
    "Inbound Sales": "Inbound Sales",
    "Technical Support": "Technical Support",
    "Collections": "Collections",
    "Retentions": "Retentions",
}

TEAM_DISPOSITION_WEIGHTS: dict[str, list[tuple[str, int]]] = {
    "Inbound Sales": [
        ("Resolved", 4),
        ("Callback", 2),
        ("Sale", 3),
        ("Escalated", 1),
    ],
    "Technical Support": [
        ("Resolved", 5),
        ("Callback", 2),
        ("Escalated", 2),
        ("Wrong Number", 1),
    ],
    "Collections": [
        ("Resolved", 3),
        ("Callback", 3),
        ("No Answer", 2),
        ("Do Not Call", 1),
        ("Voicemail", 1),
    ],
    "Retentions": [
        ("Resolved", 3),
        ("Callback", 2),
        ("Sale", 2),
        ("Escalated", 2),
        ("No Answer", 1),
    ],
}


@dataclass
class SimulationConfig:
    tenant_id: uuid.UUID
    speed_multiplier: float = 1.0
    abandon_rate_override: float | None = None
    aht_override_seconds: int | None = None
    active_agents_override: int = 50
    inject_sla_breach: bool = False
    inject_spike: bool = False
    inject_agent_dropout: int = 0
    outbound_rate: float = 0.15


class SimulationEngine:
    _instances: dict[uuid.UUID, SimulationEngine] = {}
    _tasks: dict[uuid.UUID, asyncio.Task] = {}

    def __init__(self, config: SimulationConfig) -> None:
        self.config = config
        self.interactions_generated = 0
        self.started_at: datetime | None = None
        self._spike_until: datetime | None = None
        self._sla_breach_until: datetime | None = None
        self._agent_dropout_until: datetime | None = None
        self._event_agent_dropout = 0
        self._high_abandon_until: datetime | None = None
        self._saved_abandon_rate: float | None = None
        self._low_csat_until: datetime | None = None
        self._revert_tasks: list[asyncio.Task] = []
        self._completion_tasks: list[asyncio.Task] = []
        self._paused = False
        self._pause_event = asyncio.Event()
        self._pause_event.set()

    def pause(self) -> None:
        if self._paused:
            return
        self._paused = True
        self._pause_event.clear()

    def resume(self) -> None:
        if not self._paused:
            return
        self._paused = False
        self._pause_event.set()

    async def _wait_if_paused(self) -> None:
        await self._pause_event.wait()

    async def _interruptible_sleep(self, seconds: float) -> None:
        remaining = seconds
        while remaining > 0:
            await self._wait_if_paused()
            chunk = min(remaining, 0.5)
            await asyncio.sleep(chunk)
            remaining -= chunk

    @classmethod
    def pause_for(cls, tenant_id: uuid.UUID) -> bool:
        instance = cls._instances.get(tenant_id)
        if instance is None:
            return False
        instance.pause()
        return True

    @classmethod
    def resume_for(cls, tenant_id: uuid.UUID) -> bool:
        instance = cls._instances.get(tenant_id)
        if instance is None:
            return False
        instance.resume()
        return True

    @classmethod
    def get(cls, tenant_id: uuid.UUID) -> SimulationEngine | None:
        return cls._instances.get(tenant_id)

    @classmethod
    async def restart(cls, config: SimulationConfig) -> tuple[SimulationEngine, int]:
        await cls.stop(config.tenant_id)
        from app.services.webhook_recompute import reset_tenant_live_data

        deleted = await reset_tenant_live_data(config.tenant_id)
        instance = await cls.start(config)
        return instance, deleted

    @classmethod
    async def start(cls, config: SimulationConfig) -> SimulationEngine:
        await cls.stop(config.tenant_id)
        instance = cls(config=config)
        instance.started_at = datetime.now(timezone.utc)
        cls._instances[config.tenant_id] = instance
        task = asyncio.create_task(instance._run(), name=f"simulation-{config.tenant_id}")
        cls._tasks[config.tenant_id] = task
        return instance

    @classmethod
    async def stop(cls, tenant_id: uuid.UUID) -> None:
        task = cls._tasks.pop(tenant_id, None)
        if task and not task.done():
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass
        instance = cls._instances.pop(tenant_id, None)
        if instance:
            for revert_task in instance._revert_tasks:
                if not revert_task.done():
                    revert_task.cancel()
            instance._revert_tasks.clear()
            for completion_task in instance._completion_tasks:
                if not completion_task.done():
                    completion_task.cancel()
            instance._completion_tasks.clear()

    @classmethod
    def status(cls, tenant_id: uuid.UUID) -> dict[str, Any]:
        instance = cls._instances.get(tenant_id)
        if instance is None:
            return {
                "running": False,
                "paused": False,
                "config": None,
                "interactions_generated": 0,
                "started_at": None,
            }
        return {
            "running": True,
            "paused": instance._paused,
            "config": _config_to_dict(instance.config),
            "interactions_generated": instance.interactions_generated,
            "started_at": instance.started_at.isoformat() if instance.started_at else None,
        }

    def _is_spike_active(self) -> bool:
        now = datetime.now(timezone.utc)
        if self.config.inject_spike:
            return True
        return self._spike_until is not None and now < self._spike_until

    def _is_sla_breach_active(self) -> bool:
        now = datetime.now(timezone.utc)
        if self.config.inject_sla_breach:
            return True
        return self._sla_breach_until is not None and now < self._sla_breach_until

    def _effective_agent_dropout(self) -> int:
        now = datetime.now(timezone.utc)
        dropout = self.config.inject_agent_dropout
        if self._agent_dropout_until is not None and now < self._agent_dropout_until:
            dropout += self._event_agent_dropout
        return dropout

    def _effective_abandon_rate(self) -> float:
        now = datetime.now(timezone.utc)
        if self._high_abandon_until is not None and now < self._high_abandon_until:
            return 0.45
        if self.config.abandon_rate_override is not None:
            return self.config.abandon_rate_override
        return random.uniform(0.08, 0.16)

    def _is_low_csat_active(self) -> bool:
        now = datetime.now(timezone.utc)
        return self._low_csat_until is not None and now < self._low_csat_until

    def _schedule_revert(self, duration_seconds: int, revert_fn) -> None:
        async def _revert_wrapper() -> None:
            try:
                await asyncio.sleep(duration_seconds)
                revert_fn()
            except asyncio.CancelledError:
                revert_fn()
                raise

        task = asyncio.create_task(_revert_wrapper())
        self._revert_tasks.append(task)

    async def inject_event(
        self,
        event_type: str,
        duration_seconds: int,
        *,
        agent_count: int | None = None,
    ) -> None:
        now = datetime.now(timezone.utc)
        until = now + timedelta(seconds=duration_seconds)

        if event_type == "spike":
            self._spike_until = until
            self._schedule_revert(duration_seconds, lambda: setattr(self, "_spike_until", None))
        elif event_type == "sla_breach":
            self._sla_breach_until = until
            self._schedule_revert(duration_seconds, lambda: setattr(self, "_sla_breach_until", None))
        elif event_type == "agent_dropout":
            self._event_agent_dropout = agent_count or 0
            self._agent_dropout_until = until

            def _revert_dropout() -> None:
                self._agent_dropout_until = None
                self._event_agent_dropout = 0

            self._schedule_revert(duration_seconds, _revert_dropout)
        elif event_type == "high_abandon":
            if self._saved_abandon_rate is None:
                self._saved_abandon_rate = self.config.abandon_rate_override
            self._high_abandon_until = until

            def _revert_abandon() -> None:
                self._high_abandon_until = None
                self.config.abandon_rate_override = self._saved_abandon_rate
                self._saved_abandon_rate = None

            self._schedule_revert(duration_seconds, _revert_abandon)
        elif event_type == "low_csat":
            self._low_csat_until = until
            self._schedule_revert(duration_seconds, lambda: setattr(self, "_low_csat_until", None))
        else:
            raise ValueError(f"Unsupported event_type: {event_type}")

    async def _run(self) -> None:
        try:
            while True:
                await self._wait_if_paused()
                base = random.uniform(8, 15)
                if self._is_spike_active():
                    base = base / 3
                sleep_seconds = base / max(self.config.speed_multiplier, 0.01)
                await self._interruptible_sleep(sleep_seconds)
                await self._wait_if_paused()
                await self._generate_interaction()
                self.interactions_generated += 1
        except asyncio.CancelledError:
            logger.info("Simulation stopped for tenant %s", self.config.tenant_id)
            raise

    def _schedule_call_completion(
        self,
        interaction_id: uuid.UUID,
        *,
        talk_time: int,
        hold_time: int,
        wrap_time: int,
        outcome: dict[str, Any],
    ) -> None:
        task = asyncio.create_task(
            self._complete_call(
                interaction_id,
                talk_time=talk_time,
                hold_time=hold_time,
                wrap_time=wrap_time,
                outcome=outcome,
            ),
            name=f"sim-complete-{interaction_id}",
        )
        self._completion_tasks.append(task)

        def _cleanup(done: asyncio.Task) -> None:
            if done in self._completion_tasks:
                self._completion_tasks.remove(done)

        task.add_done_callback(_cleanup)

    async def _complete_call(
        self,
        interaction_id: uuid.UUID,
        *,
        talk_time: int,
        hold_time: int,
        wrap_time: int,
        outcome: dict[str, Any],
    ) -> None:
        """Simulate handle time in real wall-clock seconds, then persist scaled durations."""
        planned_total = talk_time + hold_time + wrap_time
        if planned_total <= 0:
            planned_total = 1
        wall_clock = planned_total / max(self.config.speed_multiplier, 0.01)
        wall_clock = min(max(wall_clock, SIM_MIN_WALL_CLOCK), SIM_MAX_WALL_CLOCK)
        try:
            await asyncio.sleep(wall_clock)
        except asyncio.CancelledError:
            raise

        scale = wall_clock / planned_total
        actual_talk = max(1, int(talk_time * scale)) if talk_time > 0 else 0
        actual_hold = int(hold_time * scale)
        actual_wrap = max(0, int(wrap_time * scale))
        duration = actual_talk + actual_hold + actual_wrap
        ended_at = datetime.now(timezone.utc)

        settings = get_settings()
        engine = create_engine_from_settings(settings)
        session_factory = create_session_factory(engine)

        async with session_factory() as session:
            interaction = await session.get(Interaction, interaction_id)
            if interaction is None or interaction.ended_at is not None:
                return
            interaction.ended_at = ended_at
            interaction.duration_seconds = duration
            interaction.talk_time_seconds = actual_talk
            interaction.hold_time_seconds = actual_hold
            interaction.wrap_time_seconds = actual_wrap
            interaction.disposition_id = outcome.get("disposition_id")
            interaction.disposition_name = outcome.get("disposition_name")
            interaction.voicemail = outcome.get("disposition_name") == "Voicemail"
            if interaction.direction == "outbound":
                interaction.dial_outcome = (
                    "voicemail" if interaction.voicemail else "answered" if interaction.answered_at else "no_answer"
                )
            interaction.csat_score = outcome.get("csat_score")
            interaction.nps_score = outcome.get("nps_score")
            interaction.fcr = outcome.get("fcr")
            interaction.resolution_status = outcome.get("resolution_status")
            await session.commit()

        await recompute_tenant_live(tenant_id=self.config.tenant_id)

    def _load_realtime_thresholds(self, tenant: Tenant | None) -> tuple[int, int]:
        raw = (tenant.settings or {}) if tenant else {}
        sla_seconds = int(raw.get("realtime_sla_seconds") or 20)
        short_abandon = int(raw.get("short_abandon_seconds") or 10)
        return sla_seconds, short_abandon

    def _sample_queue_time(self, *, abandoned: bool, sla_seconds: int, short_abandon: int) -> int:
        if self._is_sla_breach_active():
            return sla_seconds + random.randint(10, 60)
        if abandoned:
            if random.random() < 0.45:
                return random.randint(2, max(2, short_abandon))
            return random.randint(short_abandon + 1, 120)
        if random.random() < 0.85:
            return random.randint(2, sla_seconds)
        return random.randint(sla_seconds + 1, min(90, sla_seconds + 40))

    def _sample_handle_times(self) -> tuple[int, int, int]:
        if self.config.aht_override_seconds is not None:
            total = self.config.aht_override_seconds
            talk_time = int(total * 0.75)
            hold_time = int(total * 0.10)
            wrap_time = int(total * 0.15)
            return talk_time, hold_time, wrap_time
        talk_time = random.randint(12, 35)
        hold_time = random.randint(0, 8) if random.random() < 0.15 else 0
        wrap_time = random.randint(5, 15)
        return talk_time, hold_time, wrap_time

    def _is_outbound_interaction(self) -> bool:
        rate = max(0.0, min(1.0, self.config.outbound_rate))
        return random.random() < rate

    def _agents_for_teams(self, pool: list[Agent], team_names: set[str]) -> list[Agent]:
        return [agent for agent in pool if (agent.team_name or "") in team_names]

    def _sample_survey_outcomes(self) -> tuple[float | None, int | None, bool]:
        outcome_csat = None
        if random.random() < 0.55:
            if self._is_low_csat_active():
                outcome_csat = float(random.choices([1, 2, 3, 4, 5], weights=[30, 25, 20, 15, 10], k=1)[0])
            else:
                outcome_csat = float(random.choices([1, 2, 3, 4, 5], weights=[2, 4, 10, 30, 54], k=1)[0])

        outcome_nps = (
            random.choices(range(11), weights=[1, 1, 1, 2, 2, 3, 4, 5, 10, 12, 20], k=1)[0]
            if random.random() < 0.35
            else None
        )
        outcome_fcr = random.random() < 0.72
        return outcome_csat, outcome_nps, outcome_fcr

    def _pick_outbound_no_contact_disposition(
        self, disposition_by_name: dict[str, Disposition]
    ) -> tuple[Disposition | None, str]:
        chosen_name = random.choices(["No Answer", "Voicemail"], weights=[70, 30], k=1)[0]
        picked = disposition_by_name.get(chosen_name)
        return picked, chosen_name

    async def _generate_interaction(self) -> None:
        settings = get_settings()
        engine = create_engine_from_settings(settings)
        session_factory = create_session_factory(engine)

        async with session_factory() as session:
            agents_result = await session.execute(
                select(Agent).where(
                    Agent.tenant_id == self.config.tenant_id,
                    Agent.is_active.is_(True),
                )
            )
            agents = list(agents_result.scalars().all())
            if not agents:
                logger.warning("No agents found for tenant %s", self.config.tenant_id)
                return

            pool = agents
            if self.config.active_agents_override is not None:
                pool = pool[: max(1, self.config.active_agents_override)]

            dropout = self._effective_agent_dropout()
            if dropout > 0 and len(pool) > dropout:
                pool = pool[:-dropout]
            if not pool:
                pool = agents[:1]

            is_outbound_campaign = self._is_outbound_interaction()
            if is_outbound_campaign:
                outbound_pool = self._agents_for_teams(pool, OUTBOUND_TEAMS)
                if not outbound_pool:
                    outbound_pool = self._agents_for_teams(agents, OUTBOUND_TEAMS)
                agent = random.choice(outbound_pool or pool)
                team_name = agent.team_name if agent.team_name in OUTBOUND_TEAMS else "Collections"
                queue_name = TEAM_QUEUE_NAMES.get(team_name, "Collections")
                direction = "outbound"
                campaign_id = CAMPAIGN_ID
                abandoned = random.random() < 0.32
            else:
                agent = random.choice(pool)
                team_name = agent.team_name or "Inbound Sales"
                queue_name = TEAM_QUEUE_NAMES.get(team_name, "Inbound Sales")
                direction = "inbound"
                campaign_id = None
                is_outbound_campaign = False
                abandoned = random.random() < self._effective_abandon_rate()

            queue_result = await session.execute(
                select(Queue).where(
                    Queue.tenant_id == self.config.tenant_id,
                    Queue.name == queue_name,
                )
            )
            queue = queue_result.scalars().first()
            if queue is None:
                logger.warning("No queue '%s' for tenant %s", queue_name, self.config.tenant_id)
                return

            connector_result = await session.execute(
                select(Connector).where(
                    Connector.tenant_id == self.config.tenant_id,
                    Connector.is_active.is_(True),
                )
            )
            connector = connector_result.scalars().first()
            if connector is None:
                logger.warning("No connector for tenant %s", self.config.tenant_id)
                return

            disp_result = await session.execute(
                select(Disposition).where(
                    Disposition.tenant_id == self.config.tenant_id,
                    Disposition.is_active.is_(True),
                )
            )
            dispositions = list(disp_result.scalars().all())
            disposition_by_name = {d.name: d for d in dispositions}

            tenant = await session.get(Tenant, self.config.tenant_id)
            sla_seconds, short_abandon = self._load_realtime_thresholds(tenant)

            interaction_id = uuid.uuid4()
            external_id = str(uuid.uuid4())
            started_at = datetime.now(timezone.utc)

            talk_time = 0
            hold_time = 0
            wrap_time = 0
            duration = 0
            ring_time = random.randint(3, 12)
            answered_at = None
            ended_at = None
            csat_score = None
            nps_score = None
            fcr = None
            disposition_id = None
            disposition_name = None
            right_party_contact = None
            resolution_status = None
            pending_outcome: dict[str, Any] | None = None
            queue_time = 0

            if abandoned:
                if is_outbound_campaign:
                    ring_time = random.randint(12, 40)
                    ended_at = started_at + timedelta(seconds=ring_time)
                    duration = ring_time
                    picked, fallback_name = self._pick_outbound_no_contact_disposition(disposition_by_name)
                    disposition_name = picked.name if picked else fallback_name
                    disposition_id = picked.disposition_id if picked else None
                else:
                    queue_time = self._sample_queue_time(
                        abandoned=True, sla_seconds=sla_seconds, short_abandon=short_abandon
                    )
                    ended_at = started_at + timedelta(seconds=queue_time)
                    duration = queue_time
            else:
                planned_talk, planned_hold, planned_wrap = self._sample_handle_times()
                queue_time = (
                    random.randint(2, 8)
                    if is_outbound_campaign
                    else self._sample_queue_time(
                        abandoned=False, sla_seconds=sla_seconds, short_abandon=short_abandon
                    )
                )

                answered_at = started_at + timedelta(seconds=queue_time + ring_time)
                duration = None
                ended_at = None

                outcome_csat, outcome_nps, outcome_fcr = self._sample_survey_outcomes()
                picked = _pick_disposition(team_name, disposition_by_name)
                pending_outcome = {
                    "disposition_id": picked.disposition_id if picked else None,
                    "disposition_name": picked.name if picked else None,
                    "csat_score": outcome_csat,
                    "nps_score": outcome_nps,
                    "fcr": outcome_fcr,
                    "resolution_status": "resolved" if outcome_fcr else "unresolved",
                    "talk_time": planned_talk,
                    "hold_time": planned_hold,
                    "wrap_time": planned_wrap,
                }

                if is_outbound_campaign:
                    right_party_contact = random.random() < 0.62

            interaction = Interaction(
                interaction_id=interaction_id,
                tenant_id=self.config.tenant_id,
                connector_id=connector.connector_id,
                external_id=external_id,
                platform="aircall",
                direction=direction,
                channel="voice",
                agent_id=agent.external_id,
                agent_name=agent.name,
                queue_id=queue.external_id,
                queue_name=queue.name,
                team_name=team_name,
                started_at=started_at,
                ended_at=ended_at,
                answered_at=answered_at,
                duration_seconds=duration,
                talk_time_seconds=talk_time if not abandoned else 0,
                hold_time_seconds=hold_time if not abandoned else 0,
                queue_time_seconds=queue_time,
                wrap_time_seconds=wrap_time if not abandoned else 0,
                ring_time_seconds=ring_time if not abandoned else None,
                transfer_count=1 if random.random() < 0.08 else 0,
                transferred=random.random() < 0.08,
                abandoned=abandoned,
                voicemail=disposition_name == "Voicemail",
                dial_outcome=(
                    None
                    if direction != "outbound"
                    else "voicemail"
                    if disposition_name == "Voicemail"
                    else "answered"
                    if answered_at is not None
                    else "no_answer"
                ),
                csat_score=csat_score,
                nps_score=nps_score,
                resolution_status=resolution_status,
                disposition_id=disposition_id,
                disposition_name=disposition_name,
                campaign_id=campaign_id,
                is_outbound_campaign=is_outbound_campaign,
                dial_attempt_number=random.randint(1, 3) if is_outbound_campaign else None,
                right_party_contact=right_party_contact,
                fcr=fcr,
                tags={},
                raw_payload={"simulation": True},
            )
            session.add(interaction)
            await session.commit()

        await recompute_tenant_live(tenant_id=self.config.tenant_id)

        if not abandoned and pending_outcome is not None:
            self._schedule_call_completion(
                interaction_id,
                talk_time=pending_outcome.get("talk_time", 0),
                hold_time=pending_outcome.get("hold_time", 0),
                wrap_time=pending_outcome.get("wrap_time", 0),
                outcome=pending_outcome,
            )


def _pick_disposition(team_name: str, by_name: dict[str, Disposition]) -> Disposition | None:
    weights_spec = TEAM_DISPOSITION_WEIGHTS.get(team_name, TEAM_DISPOSITION_WEIGHTS["Inbound Sales"])
    names = [name for name, _w in weights_spec]
    weights = [w for _name, w in weights_spec]
    available = [(name, w) for name, w in zip(names, weights) if name in by_name]
    if not available:
        return None
    picked_names = [n for n, _ in available]
    picked_weights = [w for _, w in available]
    chosen_name = random.choices(picked_names, weights=picked_weights, k=1)[0]
    return by_name[chosen_name]


def _config_to_dict(config: SimulationConfig) -> dict[str, Any]:
    data = asdict(config)
    data["tenant_id"] = str(config.tenant_id)
    return data
