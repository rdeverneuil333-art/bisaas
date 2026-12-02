from __future__ import annotations

import anyio
import dataclasses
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

from app.metrics.dial_outcome import UNANSWERED_OUTCOMES, classify_dial_outcome

from .base import BaseConnector, NormalisedAgent, NormalisedInteraction, _to_datetime

logger = logging.getLogger("ccaas.analytics.connectors.amazon_connect")


DEFAULT_DISPOSITION_ATTRIBUTE = "disposition"
# Post-call survey and resolution results, when the flow stores them as contact attributes.
DEFAULT_CSAT_ATTRIBUTE = "csat_score"
DEFAULT_NPS_ATTRIBUTE = "nps_score"
DEFAULT_FCR_ATTRIBUTE = "fcr"
# AnsweringMachineDetectionStatus values that mean the call reached voicemail.
VOICEMAIL_AMD_STATUSES = frozenset({"VOICEMAIL_BEEP", "VOICEMAIL_NO_BEEP"})

# Webhook relay events that report progress only; any other event is the full contact record.
PROGRESS_EVENTS = frozenset({"ContactInitiated", "ContactConnected"})
# InitiationMethod values (AWS contact record data model).
INBOUND_METHODS = frozenset({"INBOUND", "WEBRTC_API"})
OUTBOUND_METHODS = frozenset({"OUTBOUND", "CAMPAIGN_PREVIEW", "EXTERNAL_OUTBOUND", "AGENT_REPLY", "FLOW"})
# Contacts that continue an earlier contact of the same customer.
LEG_METHODS = frozenset({"TRANSFER", "QUEUE_TRANSFER", "CALLBACK"})
# Supervisor monitoring and disconnect-flow contacts are not customer contacts.
IGNORED_METHODS = frozenset({"MONITOR", "DISCONNECT"})


def contact_direction(method: str, channel: str, campaign_id: Optional[str]) -> Optional[str]:
    """inbound/outbound from InitiationMethod; None for contacts that inherit their initial contact's."""
    if campaign_id:
        return "outbound"
    if method in INBOUND_METHODS:
        return "inbound"
    if method in OUTBOUND_METHODS:
        return "outbound"
    if method == "API":
        # StartOutboundVoiceContact (voice) dials out; StartChatContact/StartTaskContact are inbound.
        return "outbound" if channel == "voice" else "inbound"
    if method in LEG_METHODS:
        return None
    if method:
        logger.warning("Unknown Amazon Connect InitiationMethod %r; treated as inbound", method)
    return "inbound"


@dataclasses.dataclass(frozen=True)
class ContactFields:
    """Amazon Connect contact fields in one shape, from a contact record or DescribeContact."""

    external_id: str
    initiation_method: str
    channel_raw: str
    initiated_at: Optional[dt.datetime]
    connected_to_system_at: Optional[dt.datetime]
    disconnected_at: Optional[dt.datetime]
    last_updated_at: Optional[dt.datetime]
    agent_id: Optional[str]
    agent_name: Optional[str]
    agent_connected_at: Optional[dt.datetime]
    agent_present: bool
    enqueued_at: Optional[dt.datetime]
    queued: bool
    queue_id: Optional[str]
    queue_name: Optional[str]
    queue_seconds: Optional[int]
    talk_seconds: Optional[int]
    hold_seconds: Optional[int]
    wrap_seconds: Optional[int]
    initial_contact_id: Optional[str]
    previous_contact_id: Optional[str]
    handed_off: bool
    transferred_out: bool
    disconnect_reason: Optional[str]
    campaign_id: Optional[str]
    recording_url: Optional[str]
    team_id: Optional[str] = None
    team_name: Optional[str] = None


def _parse_bool(raw: str) -> Optional[bool]:
    key = raw.strip().lower()
    if key in ("true", "yes", "y", "1"):
        return True
    if key in ("false", "no", "n", "0"):
        return False
    return None


def _parse_number(raw: Optional[str]) -> Optional[float]:
    if raw is None:
        return None
    try:
        return float(raw)
    except ValueError:
        return None


def _hierarchy_level1(agent: Dict[str, Any]) -> tuple[Optional[str], Optional[str]]:
    """Team = the agent's level 1 hierarchy group (contact record Agent.HierarchyGroups)."""
    groups = agent.get("HierarchyGroups") or {}
    level1 = groups.get("Level1") if isinstance(groups, dict) else None
    if not isinstance(level1, dict):
        return None, None
    return level1.get("ARN") or level1.get("Arn"), level1.get("GroupName") or level1.get("Name")


class BackfillError(RuntimeError):
    """Backfill could not import history; the message is safe to show to an admin."""


def _seconds_between(start: Optional[dt.datetime], end: Optional[dt.datetime]) -> Optional[int]:
    if start is None or end is None:
        return None
    return max(0, int((end - start).total_seconds()))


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

    def _attribute(self, attributes: Any, setting: str, default: str) -> Optional[str]:
        name = (self.settings or {}).get(setting) or default
        if not isinstance(attributes, dict):
            return None
        value = attributes.get(name)
        if value is None or str(value).strip() == "":
            return None
        return str(value).strip()

    def _with_attribute_fields(self, normalised: NormalisedInteraction, contact: Dict[str, Any]) -> NormalisedInteraction:
        """Add outcome fields from a contact record or DescribeContact `Contact`.

        Both shapes use the same keys: AnsweringMachineDetectionStatus and Attributes
        (contact attributes). Attribute names are connector settings:
        - `disposition_attribute` (default "disposition"): the call outcome (disposition name)
        - `csat_attribute`, `nps_attribute`, `fcr_attribute`: post-call survey and resolution
        Amazon Connect has no native disposition or survey fields, so the flow or agent sets
        these attributes; contacts without them keep the fields empty.
        """
        if normalised.ignored:
            return normalised
        attributes = contact.get("Attributes") or {}
        updates: Dict[str, Any] = {}

        amd_status = str(contact.get("AnsweringMachineDetectionStatus") or "").upper()
        if amd_status in VOICEMAIL_AMD_STATUSES:
            updates["voicemail"] = True

        if normalised.is_final and normalised.direction_known and normalised.direction == "outbound":
            outcome = classify_dial_outcome(
                connected=normalised.answered_at is not None,
                disconnect_reason=normalised.disconnect_reason,
                amd_status=amd_status,
            )
            updates["dial_outcome"] = outcome
            if outcome in UNANSWERED_OUTCOMES and normalised.answered_at is not None:
                # Connected to a busy or invalid-number tone, or a fax machine: nobody answered.
                updates.update(answered_at=None, abandoned=True)

        disposition = self._attribute(attributes, "disposition_attribute", DEFAULT_DISPOSITION_ATTRIBUTE)
        if disposition:
            updates["disposition_name"] = disposition
        csat = _parse_number(self._attribute(attributes, "csat_attribute", DEFAULT_CSAT_ATTRIBUTE))
        if csat is not None:
            updates["csat_score"] = csat
        nps = _parse_number(self._attribute(attributes, "nps_attribute", DEFAULT_NPS_ATTRIBUTE))
        if nps is not None and 0 <= nps <= 10:
            updates["nps_score"] = int(nps)
        fcr_raw = self._attribute(attributes, "fcr_attribute", DEFAULT_FCR_ATTRIBUTE)
        if fcr_raw is not None and _parse_bool(fcr_raw) is not None:
            updates["fcr"] = _parse_bool(fcr_raw)

        return dataclasses.replace(normalised, **updates) if updates else normalised

    def normalise_interaction(self, raw: Dict[str, Any]) -> NormalisedInteraction:
        """Map a contact record pushed by the webhook relay.

        The relay sends a contact-record-shaped payload (`ContactId`, `Agent`, `Queue`, ...)
        with an event name. ContactInitiated and ContactConnected are progress events: they
        never set the final outcome (abandoned, transferred, voicemail) or durations, so a late
        progress event cannot undo the final contact record. Any other event (normally
        ContactDisconnected, or a re-delivered contact record) is treated as the full record.
        """
        event_type = str(raw.get("event") or raw.get("event_type") or raw.get("type") or "")
        contact = raw.get("payload") or raw.get("contact") or raw
        external_id = str(contact.get("ContactId") or contact.get("contactid") or contact.get("contact_id") or "")
        if not external_id:
            raise ValueError("Amazon Connect payload missing ContactId")

        agent = contact.get("Agent") or {}
        queue = contact.get("Queue") or {}
        if not isinstance(agent, dict):
            agent = {}
        if not isinstance(queue, dict):
            queue = {}
        progress = event_type in PROGRESS_EVENTS
        fields = ContactFields(
            external_id=external_id,
            initiation_method=str(contact.get("InitiationMethod") or "").upper(),
            channel_raw=str(contact.get("Channel") or "").upper(),
            initiated_at=_to_datetime(contact.get("InitiationTimestamp")),
            connected_to_system_at=_to_datetime(contact.get("ConnectedToSystemTimestamp")),
            disconnected_at=None if progress else _to_datetime(contact.get("DisconnectTimestamp")),
            last_updated_at=_to_datetime(contact.get("LastUpdateTimestamp")),
            agent_id=agent.get("Username"),
            agent_name=agent.get("Name") or agent.get("Username"),
            agent_connected_at=_to_datetime(agent.get("ConnectedToAgentTimestamp")),
            agent_present=bool(agent),
            enqueued_at=_to_datetime(queue.get("EnqueueTimestamp")),
            queued=bool(queue.get("EnqueueTimestamp") or queue.get("Duration") is not None),
            queue_id=queue.get("ARN"),
            queue_name=queue.get("Name"),
            queue_seconds=_to_seconds(queue.get("Duration")),
            talk_seconds=_to_seconds(agent.get("AgentInteractionDuration")),
            hold_seconds=_to_seconds(agent.get("CustomerHoldDuration")),
            wrap_seconds=_to_seconds(agent.get("AfterContactWorkDuration")),
            initial_contact_id=contact.get("InitialContactId"),
            previous_contact_id=contact.get("PreviousContactId"),
            handed_off=bool(contact.get("NextContactId")),
            transferred_out=bool(contact.get("TransferCompletedTimestamp") or contact.get("TransferredToEndpoint")),
            disconnect_reason=str(contact.get("DisconnectReason") or "") or None,
            campaign_id=(contact.get("Campaign") or {}).get("CampaignId") if isinstance(contact.get("Campaign"), dict) else None,
            recording_url=(contact.get("Recording") or {}).get("Location") if isinstance(contact.get("Recording"), dict) else None,
            team_id=_hierarchy_level1(agent)[0],
            team_name=_hierarchy_level1(agent)[1],
        )
        normalised = self._build(fields, final=not progress, raw_payload=raw)
        return self._with_attribute_fields(normalised, contact)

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
        return self._with_attribute_fields(self._normalise_describe_contact(contact, users, queues), contact)

    def _normalise_describe_contact(
        self,
        contact: Dict[str, Any],
        users: Optional[Dict[str, str]] = None,
        queues: Optional[Dict[str, Dict[str, Any]]] = None,
    ) -> NormalisedInteraction:
        """Map a DescribeContact `Contact` object to an interaction.

        DescribeContact names fields differently from the contact record stream: `Id`,
        `AgentInfo`, `QueueInfo` and `NextContacts` instead of `ContactId`, `Agent`, `Queue`
        and `NextContactId`, and it has no queue or talk durations, so they are derived from
        timestamps. `users` (user ID -> username) and `queues` (queue ID -> {"Arn", "Name"})
        translate IDs to the keys that webhooks and agent/queue sync use (username, queue ARN).
        """
        users = users or {}
        queues = queues or {}

        external_id = str(contact.get("Id") or "")
        if not external_id:
            raise ValueError("Amazon Connect contact missing Id")

        agent = contact.get("AgentInfo") or {}
        queue = contact.get("QueueInfo") or {}
        agent_user_id = agent.get("Id")
        agent_username = users.get(agent_user_id) if agent_user_id else None
        queue_key = queue.get("Id")
        queue_meta = queues.get(queue_key) if queue_key else None

        ended_at = _to_datetime(contact.get("DisconnectTimestamp"))
        enqueued_at = _to_datetime(queue.get("EnqueueTimestamp"))
        agent_connected_at = _to_datetime(agent.get("ConnectedToAgentTimestamp"))
        acw_started_at = _to_datetime(agent.get("AfterContactWorkStartTimestamp"))
        hold_seconds = _to_seconds(agent.get("AgentInitiatedHoldDuration"))
        talk_seconds = _seconds_between(agent_connected_at, acw_started_at or ended_at)
        if talk_seconds is not None and hold_seconds:
            talk_seconds = max(0, talk_seconds - hold_seconds)

        recording_url = None
        for recording in contact.get("Recordings") or []:
            if isinstance(recording, dict) and recording.get("Location"):
                recording_url = recording["Location"]
                break

        campaign = contact.get("Campaign")
        fields = ContactFields(
            external_id=external_id,
            initiation_method=str(contact.get("InitiationMethod") or "").upper(),
            channel_raw=str(contact.get("Channel") or "").upper(),
            initiated_at=_to_datetime(contact.get("InitiationTimestamp")),
            connected_to_system_at=_to_datetime(contact.get("ConnectedToSystemTimestamp")),
            disconnected_at=ended_at,
            last_updated_at=_to_datetime(contact.get("LastUpdateTimestamp")),
            agent_id=agent_username or agent_user_id,
            agent_name=agent_username,
            agent_connected_at=agent_connected_at,
            agent_present=agent_connected_at is not None,
            enqueued_at=enqueued_at,
            queued=enqueued_at is not None,
            queue_id=(queue_meta or {}).get("Arn") or queue_key,
            queue_name=(queue_meta or {}).get("Name"),
            # Enqueue to agent connect; for a contact that left the queue unanswered, to its end.
            queue_seconds=_seconds_between(enqueued_at, agent_connected_at or ended_at),
            talk_seconds=talk_seconds,
            hold_seconds=hold_seconds,
            wrap_seconds=_to_seconds(agent.get("AfterContactWorkDuration")),
            initial_contact_id=contact.get("InitialContactId"),
            previous_contact_id=contact.get("PreviousContactId"),
            handed_off=bool(contact.get("NextContacts")),
            transferred_out=False,
            disconnect_reason=str(contact.get("DisconnectReason") or "") or None,
            campaign_id=campaign.get("CampaignId") if isinstance(campaign, dict) else None,
            recording_url=recording_url,
        )
        return self._build(fields, final=True, raw_payload={"source": "describe_contact", "contact": _jsonable(contact)})

    def _build(self, f: "ContactFields", *, final: bool, raw_payload: Dict[str, Any]) -> NormalisedInteraction:
        """One mapping from Amazon Connect contact semantics to an interaction, for both sources.

        - direction: from InitiationMethod (see contact_direction). Transfer, queue transfer and
          callback contacts continue an earlier contact: they are flagged `is_transfer_leg` and take
          the direction of their initial contact when it is known (save_interaction).
          MONITOR (supervisor listening) and DISCONNECT (disconnect flow) contacts are not customer
          contacts and are ignored.
        - answered_at: inbound contacts are answered when connected to an agent
          (ConnectedToAgentTimestamp). ConnectedToSystemTimestamp is not used for them because AWS
          sets it equal to InitiationTimestamp for INBOUND. Outbound contacts are answered when the
          customer endpoint answers (ConnectedToSystemTimestamp, per AWS for OUTBOUND/CALLBACK/API).
        - abandoned (inbound): queued, never connected to an agent, not handed on to another contact
          (NextContactId), and ended. DisconnectReason CUSTOMER_DISCONNECT is not used: AWS sets it
          whenever the customer hangs up, including after talking to an agent.
        - abandoned (outbound, i.e. no answer): ended without ConnectedToSystemTimestamp.
        - transferred: the contact was transferred out (TransferCompletedTimestamp or
          TransferredToEndpoint); transfers to another agent or queue are also flagged when the
          TRANSFER contact arrives (save_interaction).
        Progress events (final=False) leave outcome flags and durations unset (None), so they never
        overwrite a final contact record.
        """
        method = f.initiation_method
        channel = "voice" if f.channel_raw == "VOICE" else "chat" if f.channel_raw == "CHAT" else f.channel_raw.lower() or "voice"
        base = dict(
            tenant_id=self.tenant_id,
            connector_id=self.connector_id,
            external_id=f.external_id,
            platform=self.platform,
            channel=channel,
            initiation_method=method or None,
            initial_contact_id=f.initial_contact_id,
            previous_contact_id=f.previous_contact_id,
            raw_payload=raw_payload,
        )
        if method in IGNORED_METHODS:
            return NormalisedInteraction(direction="inbound", ignored=True, **base)

        is_leg = method in LEG_METHODS
        direction = contact_direction(method, channel, f.campaign_id)
        outbound = direction == "outbound"
        if outbound:
            answered_at = f.connected_to_system_at
        elif method == "CALLBACK":
            # Callback: the agent is connected first, then the customer is dialled.
            answered_at = f.agent_connected_at if f.connected_to_system_at else None
        else:
            answered_at = f.agent_connected_at
            if answered_at is None and f.agent_present:
                # Relay payloads without ConnectedToAgentTimestamp: the agent took the contact when
                # it left the queue (EnqueueTimestamp + Queue.Duration), else when it arrived.
                if f.enqueued_at is not None and f.queue_seconds is not None:
                    answered_at = f.enqueued_at + dt.timedelta(seconds=f.queue_seconds)
                else:
                    answered_at = f.initiated_at

        ended = f.disconnected_at is not None
        if not final:
            abandoned = voicemail = transferred = None
        elif outbound:
            abandoned = ended and f.connected_to_system_at is None
            voicemail, transferred = False, f.transferred_out
        elif method == "CALLBACK":
            abandoned, voicemail, transferred = False, False, f.transferred_out
        else:
            abandoned = ended and f.queued and f.agent_connected_at is None and not f.agent_present and not f.handed_off
            voicemail, transferred = False, f.transferred_out

        return NormalisedInteraction(
            direction=direction or "inbound",
            direction_known=direction is not None,
            agent_id=f.agent_id,
            agent_name=f.agent_name,
            team_id=f.team_id,
            team_name=f.team_name,
            queue_id=str(f.queue_id) if f.queue_id is not None else None,
            queue_name=f.queue_name,
            started_at=f.initiated_at,
            answered_at=answered_at,
            ended_at=f.disconnected_at,
            duration_seconds=_seconds_between(f.initiated_at, f.disconnected_at) if final else None,
            talk_time_seconds=f.talk_seconds if final else None,
            hold_time_seconds=f.hold_seconds if final else None,
            queue_time_seconds=f.queue_seconds if final else None,
            wrap_time_seconds=f.wrap_seconds if final else None,
            abandoned=abandoned,
            voicemail=voicemail,
            transferred=transferred,
            transfer_count=None,
            recording_url=f.recording_url,
            tags=[],
            is_transfer_leg=is_leg,
            handed_off=f.handed_off if final else None,
            disconnect_reason=f.disconnect_reason if final else None,
            source_updated_at=f.last_updated_at,
            is_final=final,
            **base,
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
