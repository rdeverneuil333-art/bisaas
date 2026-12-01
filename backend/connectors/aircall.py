from __future__ import annotations

import anyio
import datetime as dt
import functools
import hashlib
import hmac
import uuid
from typing import Any, AsyncIterator, Dict, Optional

import requests
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Connector as ConnectorModel, Disposition
from app.db.session import create_engine_from_settings

from .base import BaseConnector, NormalisedAgent, NormalisedInteraction, _to_datetime


class AircallConnector(BaseConnector):
    BASE_URL = "https://api.aircall.io/v1"

    def __init__(
        self,
        *,
        connector_id: uuid.UUID,
        tenant_id: uuid.UUID,
        credentials: Dict[str, Any],
        settings: Dict[str, Any] | None = None,
    ) -> None:
        super().__init__(connector_id=connector_id, tenant_id=tenant_id, platform="aircall", credentials=credentials, settings=settings)

    def verify_webhook_signature(self, payload: bytes, signature: str) -> bool:
        secret = self.credentials.get("webhook_token") or ""
        if not secret:
            return False
        mac = hmac.new(secret.encode("utf-8"), payload, hashlib.sha256).hexdigest()
        return hmac.compare_digest(mac, signature)

    def normalise_interaction(self, raw: Dict[str, Any]) -> NormalisedInteraction:
        event_type = raw.get("event") or raw.get("event_type") or raw.get("type") or ""
        payload = raw.get("payload") or raw.get("call") or raw

        call_id = str(payload.get("id") or payload.get("call_id") or "")
        if not call_id:
            # Without external_id the record can't be deduped.
            raise ValueError("Aircall payload missing call id")

        direction_raw = payload.get("direction")
        direction = str(direction_raw or "").lower()
        if direction not in ("inbound", "outbound"):
            # Default to inbound to keep pipeline flowing; strict production would reject.
            direction = "inbound" if direction_raw else "inbound"

        # Aircall webhook is voice-centric in this scaffold.
        channel = "voice"

        user = payload.get("user") or {}
        team = payload.get("team") or {}

        agent_id = user.get("id")
        agent_name = user.get("name")
        queue_id = team.get("id")
        queue_name = team.get("name")

        voicemail = bool(payload.get("voicemail") or False)
        missed = bool(payload.get("missed") or False)
        abandoned = missed and not voicemail

        tags = payload.get("tags") or []
        if isinstance(tags, dict):
            tags = [tags]

        disposition_name: Optional[str] = None
        if tags:
            first_tag = tags[0]
            if isinstance(first_tag, dict):
                disposition_name = first_tag.get("name")
            elif isinstance(first_tag, str):
                disposition_name = first_tag

        started_at = _to_datetime(payload.get("started_at") or payload.get("started_at_unix"))
        answered_at = _to_datetime(payload.get("answered_at"))
        ended_at = _to_datetime(payload.get("ended_at"))

        duration_seconds = payload.get("duration")
        if isinstance(duration_seconds, float):
            duration_seconds = int(duration_seconds)

        talk_time_seconds = payload.get("talking_time")
        if isinstance(talk_time_seconds, float):
            talk_time_seconds = int(talk_time_seconds)

        queue_time_seconds = payload.get("waiting_time")
        if isinstance(queue_time_seconds, float):
            queue_time_seconds = int(queue_time_seconds)

        acw_ts = payload.get("after_call_work_completed_at")
        ended_ts_raw = payload.get("ended_at")
        if acw_ts is not None and ended_ts_raw is not None:
            acw_completed = dt.datetime.fromtimestamp(int(acw_ts), tz=dt.timezone.utc)
            ended_epoch = dt.datetime.fromtimestamp(int(ended_ts_raw), tz=dt.timezone.utc)
            wrap_time_seconds = max(0, int((acw_completed - ended_epoch).total_seconds()))
        else:
            wrap_time_seconds = 0

        recording_url = payload.get("recording")

        transfer_count = 0
        transferred = False
        if event_type.endswith("call.transferred") or event_type == "call.transferred":
            transferred = True
            transfer_count = int(payload.get("transfer_count") or 1)

        # Event-specific partial updates.
        if event_type == "call.initiated":
            return NormalisedInteraction(
                tenant_id=self.tenant_id,
                connector_id=self.connector_id,
                external_id=call_id,
                platform=self.platform,
                direction=direction,
                channel=channel,
                agent_id=str(agent_id) if agent_id is not None else None,
                agent_name=agent_name,
                queue_id=str(queue_id) if queue_id is not None else None,
                queue_name=queue_name,
                started_at=started_at,
                answered_at=None,
                ended_at=None,
                duration_seconds=None,
                talk_time_seconds=None,
                queue_time_seconds=None,
                wrap_time_seconds=wrap_time_seconds,
                abandoned=False,
                voicemail=False,
                transferred=False,
                transfer_count=0,
                recording_url=None,
                tags=tags,
                disposition_name=disposition_name,
                raw_payload=raw,
            )

        if event_type == "call.answered":
            return NormalisedInteraction(
                tenant_id=self.tenant_id,
                connector_id=self.connector_id,
                external_id=call_id,
                platform=self.platform,
                direction=direction,
                channel=channel,
                agent_id=str(agent_id) if agent_id is not None else None,
                agent_name=agent_name,
                queue_id=str(queue_id) if queue_id is not None else None,
                queue_name=queue_name,
                started_at=started_at,
                answered_at=answered_at,
                ended_at=None,
                wrap_time_seconds=wrap_time_seconds,
                abandoned=False,
                voicemail=voicemail,
                transferred=False,
                transfer_count=0,
                tags=tags,
                disposition_name=disposition_name,
                raw_payload=raw,
            )

        if event_type in ("call.hungup", "call.ended", "call.voicemail", "call.transferred"):
            # For ended/hungup/voicemail/transferred we try to fill whatever is present.
            return NormalisedInteraction(
                tenant_id=self.tenant_id,
                connector_id=self.connector_id,
                external_id=call_id,
                platform=self.platform,
                direction=direction,
                channel=channel,
                agent_id=str(agent_id) if agent_id is not None else None,
                agent_name=agent_name,
                queue_id=str(queue_id) if queue_id is not None else None,
                queue_name=queue_name,
                started_at=started_at,
                answered_at=answered_at,
                ended_at=ended_at,
                duration_seconds=duration_seconds,
                talk_time_seconds=talk_time_seconds,
                queue_time_seconds=queue_time_seconds,
                wrap_time_seconds=wrap_time_seconds,
                abandoned=abandoned,
                voicemail=voicemail,
                transferred=transferred,
                transfer_count=transfer_count,
                recording_url=recording_url,
                tags=tags,
                disposition_name=disposition_name,
                raw_payload=raw,
            )

        # Default: treat as full update if we don't recognize event name.
        return NormalisedInteraction(
            tenant_id=self.tenant_id,
            connector_id=self.connector_id,
            external_id=call_id,
            platform=self.platform,
            direction=direction,
            channel=channel,
            agent_id=str(agent_id) if agent_id is not None else None,
            agent_name=agent_name,
            queue_id=str(queue_id) if queue_id is not None else None,
            queue_name=queue_name,
            started_at=started_at,
            answered_at=answered_at,
            ended_at=ended_at,
            duration_seconds=duration_seconds,
            talk_time_seconds=talk_time_seconds,
            queue_time_seconds=queue_time_seconds,
            wrap_time_seconds=wrap_time_seconds,
            abandoned=abandoned,
            voicemail=voicemail,
            transferred=transferred,
            transfer_count=transfer_count,
            recording_url=recording_url,
            tags=tags,
            disposition_name=disposition_name,
            raw_payload=raw,
        )

    async def sync_agents(self, db: AsyncSession) -> None:
        await super().sync_agents(db)
        await self.sync_queues(db)
        await self.sync_dispositions(db, self.tenant_id)

    async def sync_dispositions(self, db: AsyncSession, tenant_id: uuid.UUID) -> int:
        from sqlalchemy.dialects.postgresql import insert as pg_insert
        from sqlalchemy.dialects.sqlite import insert as sqlite_insert

        api_key = self.credentials.get("api_key") or ""
        headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
        page = 1
        upserted = 0

        while True:
            params = {"per_page": 50, "page": page}
            resp = await anyio.to_thread.run_sync(
                functools.partial(requests.get, f"{self.BASE_URL}/tags", params=params, headers=headers, timeout=30)
            )
            resp.raise_for_status()
            data = resp.json()
            tags = data.get("tags") or data.get("items") or []
            if isinstance(tags, dict):
                tags = tags.get("tags") or []

            for tag in tags:
                external_id = str(tag.get("id") or "")
                name = tag.get("name")
                if not external_id or not name:
                    continue
                row = {
                    "tenant_id": tenant_id,
                    "connector_id": self.connector_id,
                    "external_id": external_id,
                    "name": name,
                    "category": tag.get("category"),
                    "is_active": True,
                }
                dialect = db.bind.dialect.name
                if dialect == "postgresql":
                    ins = pg_insert(Disposition.__table__).values(**row)
                else:
                    ins = sqlite_insert(Disposition.__table__).values(**row)
                stmt = ins.on_conflict_do_update(
                    index_elements=["tenant_id", "external_id", "connector_id"],
                    set_={
                        "name": name,
                        "category": tag.get("category"),
                        "is_active": True,
                    },
                )
                await db.execute(stmt)
                upserted += 1

            meta = data.get("meta") or {}
            if not meta.get("next_page_link"):
                break
            page += 1

        return upserted

    def normalise_agent(self, raw: Dict[str, Any]) -> NormalisedAgent:
        user_id = str(raw.get("id") or "")
        if not user_id:
            raise ValueError("Aircall agent missing id")
        team = raw.get("team") or {}
        return NormalisedAgent(
            tenant_id=self.tenant_id,
            connector_id=self.connector_id,
            external_id=user_id,
            agent_id=user_id,
            name=raw.get("name"),
            email=raw.get("email"),
            team_id=str(team.get("id")) if team.get("id") is not None else None,
            team_name=team.get("name"),
            is_active=bool(raw.get("is_active", True)),
            skills=raw.get("skills") or {},
        )

    def _normalise_queue(self, raw: Dict[str, Any]) -> Dict[str, Any]:
        team_id = str(raw.get("id") or "")
        if not team_id:
            raise ValueError("Aircall queue missing id")
        return {
            "tenant_id": self.tenant_id,
            "connector_id": self.connector_id,
            "queue_id": team_id,
            "external_id": team_id,
            "name": raw.get("name"),
            "channel": "voice",
            "sla_target_seconds": 20,
            "sla_target_percent": 80.0,
        }

    async def _iterate_agents_raw(self) -> AsyncIterator[Dict[str, Any]]:
        api_key = self.credentials.get("api_key") or ""
        headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
        page = 1
        while True:
            params = {"per_page": 50, "page": page}
            resp = await anyio.to_thread.run_sync(
                functools.partial(requests.get, f"{self.BASE_URL}/users", params=params, headers=headers, timeout=30)
            )
            resp.raise_for_status()
            data = resp.json()
            items = data.get("users") or data.get("items") or data or []
            if isinstance(items, dict):
                items = items.get("users") or []
            if not items:
                return
            for item in items:
                yield item
            next_link = data.get("next_page_link") or data.get("next") or None
            if not next_link:
                return
            page += 1

    async def _iterate_queues_raw(self) -> AsyncIterator[Dict[str, Any]]:
        api_key = self.credentials.get("api_key") or ""
        headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
        page = 1
        while True:
            params = {"per_page": 50, "page": page}
            resp = await anyio.to_thread.run_sync(
                functools.partial(requests.get, f"{self.BASE_URL}/teams", params=params, headers=headers, timeout=30)
            )
            resp.raise_for_status()
            data = resp.json()
            items = data.get("teams") or data.get("items") or data or []
            if isinstance(items, dict):
                items = items.get("teams") or []
            if not items:
                return
            for item in items:
                yield item
            next_link = data.get("next_page_link") or data.get("next") or None
            if not next_link:
                return
            page += 1

    async def backfill(self, db: AsyncSession, since: dt.datetime, until: dt.datetime) -> None:
        api_key = self.credentials.get("api_key") or ""
        headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
        page = 1
        while True:
            params = {
                "per_page": 50,
                "from": int(since.timestamp()),
                "to": int(until.timestamp()),
                "page": page,
            }
            resp = await anyio.to_thread.run_sync(
                functools.partial(requests.get, f"{self.BASE_URL}/calls", params=params, headers=headers, timeout=60)
            )
            resp.raise_for_status()
            data = resp.json()
            calls = data.get("calls") or data.get("items") or []
            if not calls:
                return
            for call in calls:
                interaction_raw = {"event": "call.ended", "payload": call}
                interaction = self.normalise_interaction(interaction_raw)
                await self.save_interaction(db, interaction)
            next_link = data.get("next_page_link") or data.get("next") or None
            if not next_link:
                return
            page += 1

