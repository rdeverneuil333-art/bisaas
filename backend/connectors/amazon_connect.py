from __future__ import annotations

import anyio
import datetime as dt
import functools
import hashlib
import hmac
import logging
import uuid
from typing import Any, AsyncIterator, Dict, Optional

import boto3
from botocore.exceptions import ClientError
from sqlalchemy.ext.asyncio import AsyncSession

from .base import BaseConnector, NormalisedAgent, NormalisedInteraction, _to_datetime

logger = logging.getLogger("ccaas.analytics.connectors.amazon_connect")


class BackfillError(RuntimeError):
    """Backfill could not import history; the message is safe to show to an admin."""


def _to_seconds(value: Any) -> Optional[int]:
    if value is None:
        return None
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        v = int(value)
        # Heuristic: treat millisecond durations as > 1e9.
        if v > 1_000_000_000:
            v = v // 1000
        return v
    return None


class AmazonConnectConnector(BaseConnector):
    def __init__(
        self,
        *,
        connector_id: uuid.UUID,
        tenant_id: uuid.UUID,
        credentials: Dict[str, Any],
        settings: Dict[str, Any] | None = None,
    ) -> None:
        super().__init__(connector_id=connector_id, tenant_id=tenant_id, platform="amazon_connect", credentials=credentials, settings=settings)

    def _connect_client(self):
        access_key_id = self.credentials.get("access_key_id") or ""
        secret_access_key = self.credentials.get("secret_access_key") or ""
        region = self.credentials.get("region") or "us-east-1"
        return boto3.client(
            "connect",
            aws_access_key_id=access_key_id,
            aws_secret_access_key=secret_access_key,
            region_name=region,
        )

    def verify_webhook_signature(self, payload: bytes, signature: str) -> bool:
        # Amazon Connect webhook verification varies by deployment.
        # In this scaffold we support a generic HMAC-SHA256 over the body using `webhook_secret`.
        secret = self.settings.get("webhook_secret") or self.credentials.get("webhook_secret") or ""
        if not secret:
            return False
        mac = hmac.new(secret.encode("utf-8"), payload, hashlib.sha256).hexdigest()
        return hmac.compare_digest(mac, signature)

    def normalise_interaction(self, raw: Dict[str, Any]) -> NormalisedInteraction:
        event_type = raw.get("event") or raw.get("event_type") or raw.get("type") or ""
        contact = raw.get("payload") or raw.get("contact") or raw

        external_id = str(contact.get("ContactId") or contact.get("ContactId".lower()) or contact.get("contact_id") or "")
        if not external_id:
            raise ValueError("Amazon Connect payload missing ContactId")

        initiation_method = str(contact.get("InitiationMethod") or "").upper()
        direction = "inbound" if initiation_method == "INBOUND" else "outbound"

        channel_raw = str(contact.get("Channel") or "").upper()
        channel = "voice" if channel_raw == "VOICE" else "chat" if channel_raw == "CHAT" else channel_raw.lower() or "voice"

        agent = contact.get("Agent") or {}
        queue = contact.get("Queue") or {}

        agent_id = agent.get("Username")
        agent_name = agent.get("ARN") or agent.get("Name")
        queue_id = queue.get("ARN")
        queue_name = queue.get("Name")

        started_at = _to_datetime(contact.get("InitiationTimestamp"))
        answered_at = _to_datetime(contact.get("ConnectedToSystemTimestamp"))
        ended_at = _to_datetime(contact.get("DisconnectTimestamp"))

        talk_time_seconds = _to_seconds((agent.get("AgentInteractionDuration")))
        hold_time_seconds = _to_seconds((agent.get("CustomerHoldDuration")))
        wrap_time_seconds = _to_seconds((agent.get("AfterContactWorkDuration")))
        queue_time_seconds = _to_seconds((queue.get("Duration")))

        recording_url = None
        recording = contact.get("Recording") or {}
        if isinstance(recording, dict):
            recording_url = recording.get("Location")

        disconnect_reason = str(contact.get("DisconnectReason") or "")
        abandoned = disconnect_reason == "CUSTOMER_DISCONNECT"
        voicemail = False
        transferred = False
        transfer_count = 0

        # Event-specific partial updates.
        if event_type == "ContactInitiated":
            return NormalisedInteraction(
                tenant_id=self.tenant_id,
                connector_id=self.connector_id,
                external_id=external_id,
                platform=self.platform,
                direction=direction,
                channel=channel,
                agent_id=agent_id,
                agent_name=agent_name,
                queue_id=str(queue_id) if queue_id is not None else None,
                queue_name=queue_name,
                started_at=started_at,
                answered_at=None,
                ended_at=None,
                duration_seconds=None,
                talk_time_seconds=None,
                hold_time_seconds=None,
                queue_time_seconds=None,
                wrap_time_seconds=None,
                ring_time_seconds=None,
                abandoned=False,
                voicemail=False,
                transferred=False,
                transfer_count=0,
                recording_url=None,
                tags=[],
                raw_payload=raw,
            )

        if event_type == "ContactConnected":
            return NormalisedInteraction(
                tenant_id=self.tenant_id,
                connector_id=self.connector_id,
                external_id=external_id,
                platform=self.platform,
                direction=direction,
                channel=channel,
                agent_id=agent_id,
                agent_name=agent_name,
                queue_id=str(queue_id) if queue_id is not None else None,
                queue_name=queue_name,
                started_at=started_at,
                answered_at=answered_at,
                ended_at=None,
                abandoned=False,
                voicemail=False,
                transferred=False,
                transfer_count=0,
                tags=[],
                raw_payload=raw,
            )

        if event_type == "ContactDisconnected":
            return NormalisedInteraction(
                tenant_id=self.tenant_id,
                connector_id=self.connector_id,
                external_id=external_id,
                platform=self.platform,
                direction=direction,
                channel=channel,
                agent_id=agent_id,
                agent_name=agent_name,
                queue_id=str(queue_id) if queue_id is not None else None,
                queue_name=queue_name,
                started_at=started_at,
                answered_at=answered_at,
                ended_at=ended_at,
                duration_seconds=None,
                talk_time_seconds=talk_time_seconds,
                hold_time_seconds=hold_time_seconds,
                queue_time_seconds=queue_time_seconds,
                wrap_time_seconds=wrap_time_seconds,
                abandoned=abandoned,
                voicemail=voicemail,
                transferred=transferred,
                transfer_count=transfer_count,
                recording_url=recording_url,
                tags=[],
                raw_payload=raw,
            )

        return NormalisedInteraction(
            tenant_id=self.tenant_id,
            connector_id=self.connector_id,
            external_id=external_id,
            platform=self.platform,
            direction=direction,
            channel=channel,
            agent_id=agent_id,
            agent_name=agent_name,
            queue_id=str(queue_id) if queue_id is not None else None,
            queue_name=queue_name,
            started_at=started_at,
            answered_at=answered_at,
            ended_at=ended_at,
            talk_time_seconds=talk_time_seconds,
            hold_time_seconds=hold_time_seconds,
            queue_time_seconds=queue_time_seconds,
            wrap_time_seconds=wrap_time_seconds,
            abandoned=abandoned,
            voicemail=voicemail,
            transferred=transferred,
            transfer_count=transfer_count,
            recording_url=recording_url,
            tags=[],
            raw_payload=raw,
        )

    def normalise_agent(self, raw: Dict[str, Any]) -> NormalisedAgent:
        user_id = str(raw.get("UserId") or raw.get("Username") or "")
        if not user_id:
            raise ValueError("Amazon Connect agent missing UserId/Username")
        return NormalisedAgent(
            tenant_id=self.tenant_id,
            connector_id=self.connector_id,
            external_id=user_id,
            agent_id=user_id,
            name=raw.get("Name"),
            email=raw.get("Email"),
            team_id=None,
            team_name=None,
            is_active=True,
            skills=raw.get("Skills") or {},
        )

    def _normalise_queue(self, raw: Dict[str, Any]) -> Dict[str, Any]:
        queue_id = str(raw.get("QueueId") or raw.get("Arn") or raw.get("ARN") or "")
        if not queue_id:
            raise ValueError("Amazon Connect queue missing QueueId/Arn")
        channel = "voice"
        return {
            "tenant_id": self.tenant_id,
            "connector_id": self.connector_id,
            "queue_id": queue_id,
            "external_id": queue_id,
            "name": raw.get("Name"),
            "channel": channel,
            "sla_target_seconds": 20,
            "sla_target_percent": 80.0,
        }

    async def _iterate_agents_raw(self) -> AsyncIterator[Dict[str, Any]]:
        # Full implementation would paginate through connect_client.list_users.
        # We still provide a functioning iterator in the scaffold.
        access_key_id = self.credentials.get("access_key_id") or ""
        secret_access_key = self.credentials.get("secret_access_key") or ""
        region = self.credentials.get("region") or "us-east-1"
        instance_id = self.credentials.get("instance_id") or self.credentials.get("instanceId")
        if not instance_id:
            return

        connect = boto3.client(
            "connect",
            aws_access_key_id=access_key_id,
            aws_secret_access_key=secret_access_key,
            region_name=region,
        )

        next_token = None
        while True:
            params: Dict[str, Any] = {"InstanceId": instance_id, "MaxResults": 50}
            if next_token:
                params["NextToken"] = next_token
            resp = await anyio.to_thread.run_sync(functools.partial(connect.list_users, **params))
            users = resp.get("UserSummaryList") or []
            for u in users:
                yield u
            next_token = resp.get("NextToken")
            if not next_token:
                return

    async def _iterate_queues_raw(self) -> AsyncIterator[Dict[str, Any]]:
        access_key_id = self.credentials.get("access_key_id") or ""
        secret_access_key = self.credentials.get("secret_access_key") or ""
        region = self.credentials.get("region") or "us-east-1"
        instance_id = self.credentials.get("instance_id") or self.credentials.get("instanceId")
        if not instance_id:
            return

        connect = boto3.client(
            "connect",
            aws_access_key_id=access_key_id,
            aws_secret_access_key=secret_access_key,
            region_name=region,
        )

        next_token = None
        while True:
            params: Dict[str, Any] = {"InstanceId": instance_id, "MaxResults": 50}
            if next_token:
                params["NextToken"] = next_token
            resp = await anyio.to_thread.run_sync(functools.partial(connect.list_queues, **params))
            queues = resp.get("QueueSummaryList") or []
            for q in queues:
                yield q
            next_token = resp.get("NextToken")
            if not next_token:
                return

    def normalise_describe_contact(
        self,
        contact: Dict[str, Any],
        users: Optional[Dict[str, str]] = None,
        queues: Optional[Dict[str, Dict[str, Any]]] = None,
    ) -> NormalisedInteraction:
        """Map a DescribeContact `Contact` object to an interaction.

        DescribeContact names fields differently from the contact event stream: `Id`,
        `AgentInfo` and `QueueInfo` instead of `ContactId`, `Agent` and `Queue`. It
        gives the agent's user ID and the queue ID, so `users` (user ID -> username)
        and `queues` (queue ID -> {"Arn", "Name"}) translate them to the keys that
        webhooks and agent/queue sync use (username and queue ARN).
        """
        users = users or {}
        queues = queues or {}

        external_id = str(contact.get("Id") or "")
        if not external_id:
            raise ValueError("Amazon Connect contact missing Id")

        initiation_method = str(contact.get("InitiationMethod") or "").upper()
        direction = "inbound" if initiation_method == "INBOUND" else "outbound"
        channel_raw = str(contact.get("Channel") or "").upper()
        channel = "voice" if channel_raw == "VOICE" else "chat" if channel_raw == "CHAT" else channel_raw.lower() or "voice"

        agent = contact.get("AgentInfo") or {}
        queue = contact.get("QueueInfo") or {}

        agent_user_id = agent.get("Id")
        agent_username = users.get(agent_user_id) if agent_user_id else None
        agent_id = agent_username or agent_user_id

        queue_key = queue.get("Id")
        queue_meta = queues.get(queue_key) if queue_key else None
        queue_id = (queue_meta or {}).get("Arn") or queue_key
        queue_name = (queue_meta or {}).get("Name")

        started_at = _to_datetime(contact.get("InitiationTimestamp"))
        answered_at = _to_datetime(contact.get("ConnectedToSystemTimestamp"))
        ended_at = _to_datetime(contact.get("DisconnectTimestamp"))
        enqueued_at = _to_datetime(queue.get("EnqueueTimestamp"))
        agent_connected_at = _to_datetime(agent.get("ConnectedToAgentTimestamp"))

        hold_time_seconds = _to_seconds(agent.get("AgentInitiatedHoldDuration"))
        wrap_time_seconds = _to_seconds(agent.get("AfterContactWorkDuration"))

        def _seconds_between(start: Optional[dt.datetime], end: Optional[dt.datetime]) -> Optional[int]:
            if start is None or end is None:
                return None
            return max(0, int((end - start).total_seconds()))

        duration_seconds = _seconds_between(started_at, ended_at)
        queue_time_seconds = _seconds_between(enqueued_at, agent_connected_at or ended_at)
        talk_time_seconds = _seconds_between(agent_connected_at, ended_at)
        if talk_time_seconds is not None and hold_time_seconds:
            talk_time_seconds = max(0, talk_time_seconds - hold_time_seconds)

        recording_url = None
        for recording in contact.get("Recordings") or []:
            if isinstance(recording, dict) and recording.get("Location"):
                recording_url = recording["Location"]
                break

        disconnect_reason = str(contact.get("DisconnectReason") or "")
        return NormalisedInteraction(
            tenant_id=self.tenant_id,
            connector_id=self.connector_id,
            external_id=external_id,
            platform=self.platform,
            direction=direction,
            channel=channel,
            agent_id=agent_id,
            agent_name=agent_username,
            queue_id=str(queue_id) if queue_id is not None else None,
            queue_name=queue_name,
            started_at=started_at,
            answered_at=answered_at,
            ended_at=ended_at,
            duration_seconds=duration_seconds,
            talk_time_seconds=talk_time_seconds,
            hold_time_seconds=hold_time_seconds,
            queue_time_seconds=queue_time_seconds,
            wrap_time_seconds=wrap_time_seconds,
            abandoned=disconnect_reason == "CUSTOMER_DISCONNECT",
            voicemail=False,
            transferred=False,
            transfer_count=0,
            recording_url=recording_url,
            tags=[],
            raw_payload={"source": "describe_contact", "contact": _jsonable(contact)},
        )

    async def _lookup_maps(self, connect: Any, instance_id: str) -> tuple[Dict[str, str], Dict[str, Dict[str, Any]]]:
        users: Dict[str, str] = {}
        queues: Dict[str, Dict[str, Any]] = {}
        for op, list_key, sink in (("list_users", "UserSummaryList", "users"), ("list_queues", "QueueSummaryList", "queues")):
            next_token: Optional[str] = None
            while True:
                params: Dict[str, Any] = {"InstanceId": instance_id, "MaxResults": 100}
                if next_token:
                    params["NextToken"] = next_token
                resp = await anyio.to_thread.run_sync(functools.partial(getattr(connect, op), **params))
                for item in resp.get(list_key) or []:
                    if not item.get("Id"):
                        continue
                    if sink == "users":
                        users[item["Id"]] = item.get("Username") or item["Id"]
                    else:
                        queues[item["Id"]] = {"Arn": item.get("Arn"), "Name": item.get("Name")}
                next_token = resp.get("NextToken")
                if not next_token:
                    break
        return users, queues

    async def backfill(
        self,
        db: AsyncSession,
        since: dt.datetime,
        until: dt.datetime,
    ) -> int:
        """Import contacts initiated between `since` and `until`. Returns the number saved.

        Raises BackfillError when Amazon Connect cannot be queried, or when contacts were
        found but none of them could be saved, so a failed import is never reported as ok.
        """
        instance_id = self.credentials.get("instance_id") or self.credentials.get("instanceId")
        if not instance_id:
            raise BackfillError("Connector has no Amazon Connect instance ID")

        if since.tzinfo is None:
            since = since.replace(tzinfo=dt.timezone.utc)
        if until.tzinfo is None:
            until = until.replace(tzinfo=dt.timezone.utc)

        connect = self._connect_client()
        try:
            users, queues = await self._lookup_maps(connect, instance_id)
        except ClientError as exc:
            raise BackfillError(f"Could not list Amazon Connect users and queues: {_aws_error(exc)}") from exc

        found = 0
        processed = 0
        next_token: Optional[str] = None

        while True:
            params: Dict[str, Any] = {
                "InstanceId": instance_id,
                "TimeRange": {
                    "Type": "INITIATION_TIMESTAMP",
                    "StartTime": since,
                    "EndTime": until,
                },
                "MaxResults": 100,
            }
            if next_token:
                params["NextToken"] = next_token

            try:
                resp = await anyio.to_thread.run_sync(functools.partial(connect.search_contacts, **params))
            except ClientError as exc:
                raise BackfillError(f"Amazon Connect contact search failed: {_aws_error(exc)}") from exc

            for summary in resp.get("Contacts") or []:
                contact_id = summary.get("Id")
                if not contact_id:
                    continue
                found += 1

                try:
                    detail = await anyio.to_thread.run_sync(
                        functools.partial(
                            connect.describe_contact,
                            InstanceId=instance_id,
                            ContactId=contact_id,
                        )
                    )
                except ClientError as exc:
                    logger.error("Amazon Connect describe_contact failed for %s: %s", contact_id, exc)
                    continue

                try:
                    normalised = self.normalise_describe_contact(detail.get("Contact") or {}, users, queues)
                    # Savepoint per contact: one failed insert must not abort the whole transaction.
                    async with db.begin_nested():
                        await self.save_interaction(db, normalised)
                    processed += 1
                except Exception:
                    logger.exception("Failed to normalise/save Amazon Connect contact %s", contact_id)

            next_token = resp.get("NextToken")
            if not next_token:
                break

        if found and not processed:
            raise BackfillError(f"Found {found} contacts but none could be imported; see server logs")
        if processed < found:
            logger.warning("Amazon Connect backfill imported %s of %s contacts", processed, found)
        return processed


def _aws_error(exc: ClientError) -> str:
    err = (getattr(exc, "response", None) or {}).get("Error") or {}
    return str(err.get("Code") or err.get("Message") or exc)


def _jsonable(value: Any) -> Any:
    """DescribeContact returns datetimes; raw_payload is stored as JSON."""
    if isinstance(value, dt.datetime):
        return value.isoformat()
    if isinstance(value, dict):
        return {k: _jsonable(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_jsonable(v) for v in value]
    return value
