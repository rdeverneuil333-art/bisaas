from __future__ import annotations

from typing import Any, Dict, List, Optional, TypedDict

from app.metrics.catalog import CATEGORY_ORDER, METRIC_CATALOG, MetricDefinition


class MetricDictionaryEntry(TypedDict, total=False):
    id: str
    label: str
    category: str
    unit: str
    kind: str
    surfaces: str
    formula: str
    scope: str
    notes: str


DICTIONARY_META = {
    "title": "CCPulse Metrics Data Dictionary",
    "subtitle": "Historical and live contact-centre metrics — definitions, formulas, and scope",
    "version": "1.1",
    "updated": "July 2026",
}

PREDICATES = {
    "completed": "abandoned = false AND ended_at IS NOT NULL",
    "handle": "talk_time_seconds + hold_time_seconds + wrap_time_seconds",
    "answered": "answered_at IS NOT NULL",
    "inbound": "direction = inbound",
    "short_abandon": "inbound AND abandoned AND queue_time_seconds ≤ short-abandon threshold (queue's, else tenant's)",
    "true_abandon": "inbound AND abandoned AND queue_time_seconds > short-abandon threshold (queue's, else tenant's)",
}

INTRO_SECTIONS = [
    {
        "id": "data-model",
        "title": "Core data model",
        "paragraphs": [
            "Primary fact table: interactions. Each row is one contact-centre interaction from a connector.",
            "Key time fields: started_at, answered_at, ended_at. Duration fields: talk, hold, queue, wrap, ring, duration_seconds.",
            "Flags: abandoned, transferred, voicemail, fcr, repeat_contact. Dimensions: direction, channel, agent, queue, team, disposition, campaign.",
            f"Completed interaction: {PREDICATES['completed']}.",
            f"Handle time (AHT canonical): {PREDICATES['handle']} on completed interactions where sum > 0. Not duration_seconds.",
        ],
    },
    {
        "id": "live-vs-historical",
        "title": "Live vs historical",
        "paragraphs": [
            "Historical (MetricsEngine): user-selected date range. Used by Report Builder, Overview, Dashboard Builder refresh, and most analytics pages. Respects BU / slicer filters when user-scoped.",
            "Live snapshot (today in the tenant time zone → now): recomputed on webhooks/simulation. Powers Live Operations, wallboard, and dashboard live overlays via REALTIME_METRIC_MAP.",
            "Service Level has three selectable calculations, all over inbound contacts queued on a queue and answered within target: answered within target / answered; answered within target / offered; answered within target / (offered - short abandons). The tenant sets a default (Admin, real-time settings); dashboards, reports, the wallboard and live pages can each select another.",
            "Live SLA figures: service_level_realtime uses each queue's target, else the tenant live target; sla_today uses per-queue targets only (as reports do). The snapshot carries every calculation (service_level_realtime__<method>, sla_today__<method>). sla_bands are met/borderline/missed counts for the achievement banner.",
        ],
    },
]

LIVE_METRIC_MAP = [
    ["total_interactions", "calls_today", "Today only on display dashboards"],
    ["calls_offered", "calls_offered", "Same definition (inbound)"],
    ["calls_answered", "calls_answered", "Live agg may include all directions"],
    ["abandon_rate", "abandon_rate_today", "Engine metric for today"],
    ["avg_handle_time", "avg_handle_time_today", "Engine metric for today"],
    ["service_level", "sla_today", "Per-queue historical SLA, not live SLA %"],
    ["avg_speed_of_answer", "avg_speed_of_answer", "Today ASA from live agg"],
]

TENANT_SETTINGS = [
    ["realtime_sla_seconds", "service_level_realtime, answered_within_service_level, sla_bands", "20 seconds"],
    ["realtime_sla_percent", "SLA Achievement banner target display", "80%"],
    ["short_abandon_seconds", "short_abandoned, true_abandoned, true_abandon_rate, live SLA denominator", "10 seconds"],
    ["Queue.sla_target_seconds", "service_level, sla_today, sla_met_count (per queue)", "Per queue config"],
    ["business_hours_start/end", "hours_breakdown on Live Ops", "8–18 tenant local"],
]

_HANDLE = PREDICATES["handle"]
_COMPLETED = PREDICATES["completed"]
_ANSWERED = PREDICATES["answered"]
_INBOUND = PREDICATES["inbound"]
_SHORT = PREDICATES["short_abandon"]
_TRUE = PREDICATES["true_abandon"]

# Enriched definitions keyed by catalog metric id.
FORMULA_OVERRIDES: Dict[str, Dict[str, str]] = {
    "total_interactions": {
        "surfaces": "Reports, Dashboards, Overview",
        "formula": "COUNT(*) where started_at in range",
        "scope": "All directions & channels",
        "notes": "Primary volume denominator for many rates.",
    },
    "inbound_count": {
        "surfaces": "Reports, Dashboards",
        "formula": f"COUNT(*) where {_INBOUND}",
        "scope": "Inbound only",
    },
    "outbound_count": {
        "surfaces": "Reports, Dashboards",
        "formula": "COUNT(*) where direction = outbound",
        "scope": "Outbound only",
    },
    "completed_count": {
        "surfaces": "Reports, Dashboards",
        "formula": f"COUNT(*) where {_COMPLETED}",
        "scope": "Non-abandoned with end time",
    },
    "calls_offered": {
        "surfaces": "Reports, Dashboards, Live (today)",
        "formula": f"COUNT(*) where {_INBOUND}",
        "scope": "Inbound offered to queue/agent",
    },
    "calls_answered": {
        "surfaces": "Reports, Dashboards, Live (today)",
        "formula": f"COUNT(*) where {_ANSWERED}",
        "scope": "All directions unless filtered",
    },
    "unanswered_count": {
        "surfaces": "Reports",
        "formula": f"COUNT(*) where {_INBOUND} AND answered_at IS NULL",
        "scope": "Inbound not answered",
    },
    "abandoned_count": {
        "surfaces": "Reports, Dashboards",
        "formula": "COUNT inbound where abandoned = true (short abandons included)",
        "scope": "Inbound. Outbound unanswered calls are No Answer, not abandons",
    },
    "abandon_rate": {
        "surfaces": "Reports, Dashboards, Live tile",
        "formula": "inbound abandons longer than the short-abandon threshold / (inbound offered − short abandons) × 100",
        "scope": "Inbound. The same figure as True Abandon Rate",
    },
    "transfer_count": {"surfaces": "Reports", "formula": "COUNT(*) where transferred = true", "scope": "All interactions"},
    "transfer_rate": {
        "surfaces": "Reports, Dashboards",
        "formula": "transfer_count / completed_count × 100",
        "scope": "Completed interactions",
    },
    "voicemail_count": {"surfaces": "Reports", "formula": "COUNT(*) where voicemail = true", "scope": "All interactions"},
    "voicemail_rate": {
        "surfaces": "Reports, Dashboards",
        "formula": "voicemail_count / total_interactions × 100",
        "scope": "All interactions",
    },
    "repeat_contact_count": {
        "surfaces": "Reports",
        "formula": "COUNT(*) where repeat_contact = true",
        "scope": "Flagged repeat contacts",
    },
    "repeat_contact_rate": {
        "surfaces": "Reports, Dashboards",
        "formula": "repeat_contact_count / total_interactions × 100",
        "scope": "All interactions",
    },
    "answer_rate": {
        "surfaces": "Reports, Dashboards",
        "formula": "calls_answered / total_interactions × 100",
        "scope": "All interactions",
    },
    "sla_met_count": {
        "surfaces": "Reports",
        "formula": "COUNT inbound answered where queue_time_seconds ≤ Queue.sla_target_seconds",
        "scope": "Per-queue SLA target; requires queue join",
    },
    "sla_breached_count": {
        "surfaces": "Reports",
        "formula": "COUNT inbound answered where queue_time_seconds > Queue.sla_target_seconds",
        "scope": "Per-queue SLA target",
    },
    "service_level": {
        "surfaces": "Reports, Dashboards, Live (sla_today)",
        "formula": "sla_met_count / denominator × 100. Denominator by selected calculation: answered; offered; or offered - short abandons",
        "scope": "Inbound contacts queued on a synced queue; per-queue targets",
    },
    "sla_compliance": {
        "surfaces": "Reports",
        "formula": "Same as service_level",
        "scope": "Alias of historical service_level",
    },
    "throughput_per_hour": {
        "surfaces": "Reports, Dashboards",
        "formula": "completed_count / elapsed hours (range start to the earlier of range end and now)",
        "scope": "Completed interactions only",
    },
    "avg_handle_time": {
        "surfaces": "Reports, Dashboards, Live (today)",
        "formula": f"AVG({_HANDLE}) where {_COMPLETED} AND {_HANDLE} > 0",
        "scope": "Talk + hold + wrap; not duration_seconds",
    },
    "avg_talk_time": {
        "surfaces": "Reports",
        "formula": "AVG(talk_time_seconds) where completed AND talk > 0",
        "scope": "Completed only",
    },
    "avg_hold_time": {
        "surfaces": "Reports",
        "formula": "AVG(hold_time_seconds) where hold > 0",
        "scope": "Any interaction with hold",
    },
    "avg_wrap_time": {
        "surfaces": "Reports",
        "formula": "AVG(wrap_time_seconds) where wrap > 0",
        "scope": "Any interaction with wrap",
    },
    "avg_queue_time": {
        "surfaces": "Reports",
        "formula": "AVG(queue_time_seconds) where completed AND queue_time NOT NULL",
        "scope": "Completed non-abandoned",
    },
    "avg_speed_of_answer": {
        "surfaces": "Reports, Dashboards, Live (today)",
        "formula": "AVG(queue_time_seconds) where answered AND queue_time NOT NULL",
        "scope": "Answered interactions only",
    },
    "avg_ring_time": {
        "surfaces": "Reports",
        "formula": "AVG(ring_time_seconds) where ring > 0",
        "scope": "Interactions with ring time",
    },
    "longest_wait_time": {
        "surfaces": "Reports",
        "formula": "MAX(queue_time_seconds) where queue_time NOT NULL",
        "scope": "All interactions in range",
    },
    "handle_time_distribution": {
        "surfaces": "Metrics API, Dashboards",
        "formula": "Bucket completed AHT into <2m, 2-5m, 5-10m, 10-20m, >20m",
        "scope": "Completed; talk+hold+wrap",
    },
    "short_abandoned_count": {
        "surfaces": "Reports, Live",
        "formula": f"COUNT where {_SHORT}",
        "scope": "Tenant-configured short threshold",
    },
    "true_abandoned_count": {
        "surfaces": "Reports, Live",
        "formula": f"COUNT where {_TRUE}",
        "scope": "Exceeds short-abandon threshold",
    },
    "true_abandon_rate": {
        "surfaces": "Reports, Live",
        "formula": "true_abandoned / (inbound offered − short_abandoned) × 100",
        "scope": "Inbound. The same figure as Abandon Rate",
    },
    "max_abandon_wait": {
        "surfaces": "Live",
        "formula": "MAX(queue_time_seconds) on true abandons today",
        "scope": "Live: null if no true abandons",
    },
    "agent_occupancy": {
        "surfaces": "Reports, Dashboards",
        "formula": "SUM(handle time) / SUM(agent shift span) × 100",
        "scope": "Approximated from first/last call per agent",
    },
    "contacts_per_hour": {
        "surfaces": "Reports, Dashboards",
        "formula": "total_interactions / elapsed hours (agent-scoped in API)",
        "scope": "Per agent in /metrics/agents",
    },
    "unique_agent_count": {
        "surfaces": "Reports",
        "formula": "COUNT(DISTINCT agent_id)",
        "scope": "Agents with interactions",
    },
    "avg_interactions_per_agent": {
        "surfaces": "Reports",
        "formula": "total_interactions / unique_agent_count",
        "scope": "All interactions",
    },
    "escalation_rate": {
        "surfaces": "Reports",
        "formula": "COUNT(transfer_count ≥ 1) / completed × 100",
        "scope": "Completed interactions",
    },
    "fcr_rate": {
        "surfaces": "Reports, Dashboards",
        "formula": "COUNT(fcr = true) / completed × 100",
        "scope": "Completed interactions",
    },
    "agent_csat_avg": {
        "surfaces": "Reports",
        "formula": "AVG(csat_score) on completed with CSAT",
        "scope": "Typically 1–5 scale",
    },
    "agent_ranking": {
        "surfaces": "Metrics API",
        "formula": "Top agents by selected metric",
        "scope": "Engine-only list output",
    },
    "csat_avg": {
        "surfaces": "Reports, Dashboards, CX",
        "formula": "AVG(csat_score) where csat NOT NULL",
        "scope": "Survey responses in range",
    },
    "csat_response_count": {
        "surfaces": "Reports",
        "formula": "COUNT where csat_score NOT NULL",
        "scope": "Survey responses",
    },
    "csat_distribution": {
        "surfaces": "Metrics API",
        "formula": "Histogram of CSAT scores",
        "scope": "Engine-only",
    },
    "nps_avg": {
        "surfaces": "Reports",
        "formula": "AVG(nps_score) where nps NOT NULL",
        "scope": "0–10 scale",
    },
    "nps_score": {
        "surfaces": "Reports, Dashboards",
        "formula": "% promoters (9–10) − % detractors (0–6)",
        "scope": "Standard NPS formula",
    },
    "nps_response_count": {"surfaces": "Reports", "formula": "COUNT where nps_score NOT NULL", "scope": "Survey responses"},
    "nps_promoters": {"surfaces": "Reports", "formula": "COUNT where nps_score ≥ 9", "scope": "Promoter bucket"},
    "nps_passives": {"surfaces": "Reports", "formula": "COUNT where nps_score 7–8", "scope": "Passive bucket"},
    "nps_detractors": {"surfaces": "Reports", "formula": "COUNT where nps_score ≤ 6", "scope": "Detractor bucket"},
    "survey_response_rate": {
        "surfaces": "Reports",
        "formula": "csat_responses / completed × 100",
        "scope": "Completed interactions denominator",
    },
    "repeat_contact_by_queue": {
        "surfaces": "Metrics API",
        "formula": "Repeat contacts grouped by queue",
        "scope": "Engine-only breakdown",
    },
    "repeat_contact_by_channel": {
        "surfaces": "Metrics API",
        "formula": "Repeat contacts grouped by channel",
        "scope": "Engine-only breakdown",
    },
    "voice_count": {"surfaces": "Reports", "formula": "COUNT where channel = voice", "scope": "Channel filter"},
    "chat_count": {"surfaces": "Reports", "formula": "COUNT where channel = chat", "scope": "Channel filter"},
    "email_count": {"surfaces": "Reports", "formula": "COUNT where channel = email", "scope": "Channel filter"},
    "sms_count": {"surfaces": "Reports", "formula": "COUNT where channel = sms", "scope": "Channel filter"},
    "channel_distribution": {
        "surfaces": "Metrics API",
        "formula": "COUNT by channel",
        "scope": "Engine-only donut data",
    },
    "disposition_distribution": {
        "surfaces": "Metrics API, Dispositions page",
        "formula": "COUNT by disposition_name",
        "scope": "Completed interactions",
    },
    "top_dispositions": {"surfaces": "Metrics API", "formula": "Top N dispositions by count", "scope": "Engine-only"},
    "disposition_by_agent": {
        "surfaces": "Metrics API",
        "formula": "Disposition counts per agent",
        "scope": "Engine-only",
    },
    "disposition_by_queue": {
        "surfaces": "Metrics API",
        "formula": "Disposition counts per queue",
        "scope": "Engine-only",
    },
    "volume_trend": {
        "surfaces": "Reports, Dashboards",
        "formula": "COUNT(*) bucketed by hour/day/week",
        "scope": "Configurable interval",
    },
    "aht_trend": {
        "surfaces": "Reports, Dashboards",
        "formula": f"AVG({_HANDLE}) per time bucket on completed",
        "scope": "Talk+hold+wrap",
    },
    "abandon_rate_trend": {
        "surfaces": "Reports",
        "formula": "Abandon Rate (inbound, short abandons excluded) per time bucket",
        "scope": "Percent per bucket",
    },
    "sla_trend": {
        "surfaces": "Reports",
        "formula": "Historical service_level per bucket",
        "scope": "Per-queue targets",
    },
    "csat_trend": {"surfaces": "Reports", "formula": "AVG(csat) per bucket", "scope": "Survey scores"},
    "fcr_trend": {"surfaces": "Reports", "formula": "FCR rate per bucket", "scope": "Completed interactions"},
    "repeat_contact_rate_trend": {
        "surfaces": "Reports",
        "formula": "Repeat rate per bucket",
        "scope": "All interactions",
    },
    "volume_heatmap": {
        "surfaces": "Metrics API, Dashboards",
        "formula": "COUNT by day-of-week × hour",
        "scope": "Matrix output",
    },
    "aht_heatmap": {
        "surfaces": "Metrics API",
        "formula": f"AVG({_HANDLE}) by DOW × hour on completed",
        "scope": "Talk+hold+wrap",
    },
    "abandon_heatmap": {
        "surfaces": "Metrics API",
        "formula": "Abandon Rate (inbound, short abandons excluded) by DOW × hour",
        "scope": "Percent matrix",
    },
    "total_dials": {
        "surfaces": "Reports, Outbound",
        "formula": "COUNT outbound calls that were placed (dial outcome not 'not dialled')",
        "scope": "Outbound only. EXPIRED, OUTBOUND_* errors and discarded previews are not dials",
    },
    "contacts_reached": {
        "surfaces": "Reports",
        "formula": "COUNT outbound dials answered by a live person (voicemail excluded)",
        "scope": "Outbound dials",
    },
    "contact_rate": {
        "surfaces": "Reports",
        "formula": "contacts_reached / total_dials × 100",
        "scope": "Outbound",
    },
    "right_party_contacts": {
        "surfaces": "Reports",
        "formula": "COUNT outbound where right_party_contact = true",
        "scope": "Outbound",
    },
    "right_party_contact_rate": {
        "surfaces": "Reports",
        "formula": "RPC / contacts reached (live answers, voicemail excluded) × 100",
        "scope": "Outbound",
    },
    "outbound_voicemail_rate": {
        "surfaces": "Reports",
        "formula": "Outbound voicemail / outbound dials × 100",
        "scope": "Outbound",
    },
    "outbound_no_answer_rate": {
        "surfaces": "Reports",
        "formula": "Rang out (TELECOM_UNANSWERED, TELECOM_TIMEOUT, TELECOM_ORIGINATOR_CANCEL, AMD_UNANSWERED, or no reason) / dials × 100",
        "scope": "Outbound dials",
    },
    "outbound_busy_rate": {
        "surfaces": "Reports",
        "formula": "Busy (TELECOM_BUSY, SIT_TONE_BUSY) / dials × 100",
        "scope": "Outbound dials",
    },
    "outbound_invalid_number_rate": {
        "surfaces": "Reports",
        "formula": "Invalid number (TELECOM_NUMBER_INVALID, SIT_TONE_INVALID_NUMBER) / dials × 100",
        "scope": "Outbound dials",
    },
    "outbound_network_failure_rate": {
        "surfaces": "Reports",
        "formula": "Network failure (TELECOM_PROBLEM, TELECOM_POTENTIAL_BLOCKING, SIT_TONE_DETECTED) / dials × 100",
        "scope": "Outbound dials",
    },
    "outbound_no_answer_count": {
        "surfaces": "Reports",
        "formula": "COUNT dials that rang out",
        "scope": "Outbound dials",
    },
    "outbound_busy_count": {
        "surfaces": "Reports",
        "formula": "COUNT dials that were busy",
        "scope": "Outbound dials",
    },
    "outbound_invalid_number_count": {
        "surfaces": "Reports",
        "formula": "COUNT dials to an invalid number",
        "scope": "Outbound dials",
    },
    "outbound_network_failure_count": {
        "surfaces": "Reports",
        "formula": "COUNT dials that failed in the network",
        "scope": "Outbound dials",
    },
    "outbound_not_dialled_count": {
        "surfaces": "Reports",
        "formula": "COUNT outbound calls never placed (EXPIRED, OUTBOUND_DESTINATION_ENDPOINT_ERROR, OUTBOUND_RESOURCE_ERROR, OUTBOUND_ATTEMPT_FAILED, OUTBOUND_PREVIEW_DISCARDED, DISCARDED)",
        "scope": "Outbound; not dials, so outside every dial-based rate",
    },
    "list_penetration": {
        "surfaces": "Reports",
        "formula": "Unique contacts dialed / list size × 100",
        "scope": "Campaign context",
    },
    "conversion_rate": {
        "surfaces": "Reports",
        "formula": "Successful outcomes / contacts reached × 100",
        "scope": "Campaign disposition driven",
    },
    "callbacks_set": {"surfaces": "Reports", "formula": "COUNT callback disposition", "scope": "Outbound/campaign"},
    "dials_per_hour": {"surfaces": "Reports", "formula": "total_dials / elapsed hours (range start to the earlier of range end and now)", "scope": "Outbound"},
    "avg_outbound_handle_time": {
        "surfaces": "Reports",
        "formula": f"AVG({_HANDLE}) on completed outbound",
        "scope": "Talk+hold+wrap",
    },
}

REALTIME_METRICS: List[Dict[str, str]] = [
    {
        "id": "calls_today",
        "label": "All Today",
        "category": "Live — Volume",
        "unit": "count",
        "surfaces": "Live Ops",
        "formula": "Same as total_interactions for tenant today (UTC midnight → now)",
        "scope": "Historical engine metric in live snapshot",
        "notes": "Maps from KPI total_today",
    },
    {
        "id": "calls_offered",
        "label": "Calls Offered",
        "category": "Live — Volume",
        "unit": "count",
        "surfaces": "Live Ops",
        "formula": f"COUNT today where {_INBOUND}",
        "scope": "Inbound only",
    },
    {
        "id": "calls_answered",
        "label": "Calls Answered",
        "category": "Live — Volume",
        "unit": "count",
        "surfaces": "Live Ops",
        "formula": f"COUNT today where {_ANSWERED}",
        "scope": "All directions in live agg",
    },
    {
        "id": "calls_active",
        "label": "Active Calls",
        "category": "Live — Volume",
        "unit": "count",
        "surfaces": "Live Ops, Wallboard",
        "formula": "COUNT open interactions today (ended_at IS NULL)",
        "scope": "Point-in-time; includes in-progress",
    },
    {
        "id": "queued_now",
        "label": "Waiting",
        "category": "Live — Volume",
        "unit": "count",
        "surfaces": "Live Ops",
        "formula": "Open + not abandoned + not answered (pre-answer queue wait)",
        "scope": "Sum across queue statuses",
    },
    {
        "id": "calls_abandoned",
        "label": "Calls Abandoned",
        "category": "Live — Volume",
        "unit": "count",
        "surfaces": "Live Ops",
        "formula": "Same count as true_abandoned (UI alias)",
        "scope": "Inbound true abandons today",
    },
    {
        "id": "true_abandoned",
        "label": "True Abandoned",
        "category": "Live — Abandonment",
        "unit": "count",
        "surfaces": "Live Ops",
        "formula": f"COUNT today where {_INBOUND} AND {_TRUE}",
        "scope": "Inbound only",
    },
    {
        "id": "short_abandoned",
        "label": "Short Abandoned",
        "category": "Live — Abandonment",
        "unit": "count",
        "surfaces": "Live Ops",
        "formula": f"COUNT today where {_INBOUND} AND {_SHORT}",
        "scope": "Excluded from live SLA denominator",
    },
    {
        "id": "true_abandon_rate",
        "label": "True Abandon Rate (Live)",
        "category": "Live — Abandonment",
        "unit": "percent",
        "surfaces": "Live Ops",
        "formula": "true_abandoned / (calls_offered − short_abandoned) × 100",
        "scope": "Inbound; tenant short-abandon setting",
    },
    {
        "id": "abandon_rate_today",
        "label": "Abandon Rate (Historical)",
        "category": "Live — Abandonment",
        "unit": "percent",
        "surfaces": "Live Ops",
        "formula": "Engine abandon_rate for today (inbound abandons longer than the threshold / (offered − short abandons))",
        "scope": "Same definition as true_abandon_rate",
    },
    {
        "id": "max_abandon_wait",
        "label": "Max Abandon Wait",
        "category": "Live — Abandonment",
        "unit": "seconds",
        "surfaces": "Live Ops",
        "formula": "MAX queue_time on true abandons today",
        "scope": "Null when no true abandons",
    },
    {
        "id": "avg_handle_time_today",
        "label": "Avg Handle Time",
        "category": "Live — Efficiency",
        "unit": "seconds",
        "surfaces": "Live Ops",
        "formula": "Engine avg_handle_time for today",
        "scope": "Talk+hold+wrap on completed",
    },
    {
        "id": "avg_speed_of_answer",
        "label": "Avg Speed of Answer",
        "category": "Live — Efficiency",
        "unit": "seconds",
        "surfaces": "Live Ops",
        "formula": "AVG(queue_time) today on answered (live agg; rounded)",
        "scope": "Today window",
    },
    {
        "id": "service_level_realtime",
        "label": "Service Level (Live)",
        "category": "Live — SLA",
        "unit": "percent",
        "surfaces": "Live Ops, SLA banner",
        "formula": "Answered within target / denominator of the selected calculation × 100, capped at 100",
        "scope": "Per-queue target, else tenant realtime SLA seconds; inbound queued contacts",
    },
    {
        "id": "answered_within_service_level",
        "label": "Answered Within Service Level",
        "category": "Live — SLA",
        "unit": "count",
        "surfaces": "Live Ops",
        "formula": "COUNT inbound answered today where queue_time ≤ tenant realtime_sla_seconds",
        "scope": "Numerator for service_level_realtime",
    },
    {
        "id": "sla_today",
        "label": "SLA Today (Historical)",
        "category": "Live — SLA",
        "unit": "percent",
        "surfaces": "Live Ops",
        "formula": "service_level for today with the selected calculation",
        "scope": "Per-queue sla_target_seconds; contacts on a synced queue",
    },
    {
        "id": "sla_bands.met",
        "label": "SLA Band — Met",
        "category": "Live — SLA",
        "unit": "count",
        "surfaces": "SLA Achievement banner",
        "formula": "Inbound answered where queue_time ≤ tenant realtime SLA seconds",
        "scope": "Banner band counts",
    },
    {
        "id": "sla_bands.borderline",
        "label": "SLA Band — Borderline",
        "category": "Live — SLA",
        "unit": "count",
        "surfaces": "SLA Achievement banner",
        "formula": "Answered between SLA seconds and borderline cap",
        "scope": "Borderline cap = SLA + max(10, 50% of SLA)",
    },
    {
        "id": "sla_bands.missed",
        "label": "SLA Band — Missed",
        "category": "Live — SLA",
        "unit": "count",
        "surfaces": "SLA Achievement banner",
        "formula": "Answered where queue_time > borderline cap",
        "scope": "Inbound only",
    },
    {
        "id": "agents_enabled",
        "label": "Enabled",
        "category": "Live — Agents",
        "unit": "count",
        "surfaces": "Live Ops",
        "formula": "COUNT active agents in presence list (sim cap may apply)",
        "scope": "Configured agent pool",
    },
    {
        "id": "agents_available",
        "label": "Available",
        "category": "Live — Agents",
        "unit": "count",
        "surfaces": "Live Ops",
        "formula": "Agents not on_call and not in ACW",
        "scope": "Mutually exclusive partition",
    },
    {
        "id": "agents_occupied_approx",
        "label": "On Call",
        "category": "Live — Agents",
        "unit": "count",
        "surfaces": "Live Ops",
        "formula": "Agents with open answered interaction (last 5 min window)",
        "scope": "Approximated from interaction data",
    },
    {
        "id": "agents_in_acw_approx",
        "label": "Not Available (ACW)",
        "category": "Live — Agents",
        "unit": "count",
        "surfaces": "Live Ops",
        "formula": "Agents in wrap state after recent call",
        "scope": "Approximated; partition sums to enabled",
    },
    {
        "id": "queue.waiting",
        "label": "Queue Waiting",
        "category": "Live — Queue status",
        "unit": "count",
        "surfaces": "Live Ops queue cards",
        "formula": "Per-queue pre-answer open count",
        "scope": "Per queue_id",
    },
    {
        "id": "queue.sla_pct",
        "label": "Queue SLA %",
        "category": "Live — Queue status",
        "unit": "percent",
        "surfaces": "Live Ops queue cards",
        "formula": "Per-queue SLA for today",
        "scope": "May differ from tenant realtime SLA",
    },
    {
        "id": "team_queue.queued",
        "label": "Team Waiting",
        "category": "Live — Charts",
        "unit": "count",
        "surfaces": "Team queue chart",
        "formula": "Waiting count by team_name today",
        "scope": "Pre-answer only",
    },
    {
        "id": "team_queue.bridged",
        "label": "Team On Call",
        "category": "Live — Charts",
        "unit": "count",
        "surfaces": "Team queue chart",
        "formula": "On-call count by team_name today",
        "scope": "Answered and open",
    },
]


def _entry_from_catalog(metric: MetricDefinition) -> MetricDictionaryEntry:
    extra = FORMULA_OVERRIDES.get(metric.id, {})
    return {
        "id": metric.id,
        "label": metric.label,
        "category": metric.category,
        "unit": metric.unit,
        "kind": "historical",
        "surfaces": extra.get("surfaces", "Reports"),
        "formula": extra.get("formula", metric.description or "See MetricsEngine"),
        "scope": extra.get("scope", ""),
        "notes": extra.get("notes", ""),
    }


def get_dictionary_payload() -> Dict[str, Any]:
    historical = [_entry_from_catalog(m) for m in METRIC_CATALOG]
    realtime = [{**row, "kind": "realtime"} for row in REALTIME_METRICS]
    categories = list(CATEGORY_ORDER) + sorted(
        {m["category"] for m in realtime if m["category"] not in CATEGORY_ORDER}
    )
    return {
        "meta": DICTIONARY_META,
        "predicates": PREDICATES,
        "intro_sections": INTRO_SECTIONS,
        "historical_metrics": historical,
        "realtime_metrics": realtime,
        "live_metric_map": [
            {"historical": row[0], "live": row[1], "notes": row[2]} for row in LIVE_METRIC_MAP
        ],
        "tenant_settings": [
            {"setting": row[0], "affects": row[1], "default": row[2]} for row in TENANT_SETTINGS
        ],
        "categories": categories,
        "counts": {
            "historical": len(historical),
            "realtime": len(realtime),
            "total": len(historical) + len(realtime),
        },
    }
