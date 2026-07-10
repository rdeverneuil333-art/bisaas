from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Optional


@dataclass(frozen=True)
class MetricDefinition:
    id: str
    label: str
    category: str
    description: str = ""
    aggregate_sql: bool = True
    engine_only: bool = False
    requires_queue_join: bool = False
    outbound_only: bool = False
    distribution: bool = False


def _m(
    id: str,
    label: str,
    category: str,
    *,
    description: str = "",
    aggregate_sql: bool = True,
    engine_only: bool = False,
    requires_queue_join: bool = False,
    outbound_only: bool = False,
    distribution: bool = False,
) -> MetricDefinition:
    return MetricDefinition(
        id=id,
        label=label,
        category=category,
        description=description,
        aggregate_sql=aggregate_sql,
        engine_only=engine_only,
        requires_queue_join=requires_queue_join,
        outbound_only=outbound_only,
        distribution=distribution,
    )


METRIC_CATALOG: List[MetricDefinition] = [
    # Volume
    _m("total_interactions", "Total Interactions", "Volume"),
    _m("inbound_count", "Inbound Interactions", "Volume"),
    _m("outbound_count", "Outbound Interactions", "Volume"),
    _m("completed_count", "Completed Interactions", "Volume"),
    _m("abandoned_count", "Abandoned Calls", "Volume"),
    _m(
        "abandon_rate",
        "Abandon Rate",
        "Volume",
        description="Percentage of interactions abandoned before answer.",
    ),
    _m("transfer_count", "Transfers", "Volume"),
    _m("transfer_rate", "Transfer Rate", "Volume"),
    _m("voicemail_count", "Voicemails", "Volume"),
    _m("repeat_contact_count", "Repeat Contacts", "Volume"),
    _m("repeat_contact_rate", "Repeat Contact Rate", "Volume"),
    # Time
    _m("avg_handle_time", "Average Handle Time", "Time", description="Seconds."),
    _m("avg_talk_time", "Average Talk Time", "Time"),
    _m("avg_hold_time", "Average Hold Time", "Time"),
    _m("avg_wrap_time", "Average Wrap Time", "Time"),
    _m("avg_queue_time", "Average Queue Time", "Time"),
    _m("avg_speed_of_answer", "Average Speed of Answer", "Time"),
    _m("avg_ring_time", "Average Ring Time", "Time"),
    _m("longest_wait_time", "Longest Wait Time", "Time"),
    _m(
        "handle_time_distribution",
        "Handle Time Distribution",
        "Time",
        aggregate_sql=False,
        engine_only=True,
        distribution=True,
    ),
    # Queue / SLA
    _m("calls_offered", "Calls Offered", "Queue / SLA"),
    _m("calls_answered", "Calls Answered", "Queue / SLA"),
    _m("answer_rate", "Answer Rate", "Queue / SLA"),
    _m("sla_met_count", "SLA Met Count", "Queue / SLA", requires_queue_join=True),
    _m("sla_breached_count", "SLA Breached Count", "Queue / SLA", requires_queue_join=True),
    _m("service_level", "Service Level %", "Queue / SLA", requires_queue_join=True),
    _m("sla_compliance", "SLA Compliance %", "Queue / SLA", requires_queue_join=True),
    _m("throughput_per_hour", "Throughput per Hour", "Queue / SLA"),
    # Agent
    _m(
        "agent_occupancy",
        "Agent Occupancy %",
        "Agent",
        aggregate_sql=False,
        engine_only=True,
    ),
    _m("contacts_per_hour", "Contacts per Hour", "Agent"),
    _m("escalation_rate", "Escalation Rate", "Agent"),
    _m("fcr_rate", "First Contact Resolution Rate", "Agent"),
    _m("agent_csat_avg", "Agent CSAT Average", "Agent"),
    _m(
        "agent_ranking",
        "Agent Ranking",
        "Agent",
        aggregate_sql=False,
        engine_only=True,
    ),
    # Customer experience
    _m("csat_avg", "CSAT Average", "Customer Experience"),
    _m(
        "csat_distribution",
        "CSAT Distribution",
        "Customer Experience",
        aggregate_sql=False,
        engine_only=True,
        distribution=True,
    ),
    _m("nps_avg", "NPS Average", "Customer Experience"),
    _m("nps_score", "NPS Score", "Customer Experience", aggregate_sql=False, engine_only=True),
    _m("nps_promoters", "NPS Promoters", "Customer Experience"),
    _m("nps_passives", "NPS Passives", "Customer Experience"),
    _m("nps_detractors", "NPS Detractors", "Customer Experience"),
    _m("survey_response_rate", "Survey Response Rate", "Customer Experience"),
    # Dispositions
    _m(
        "disposition_distribution",
        "Disposition Distribution",
        "Dispositions",
        aggregate_sql=False,
        engine_only=True,
        distribution=True,
    ),
    _m(
        "top_dispositions",
        "Top Dispositions",
        "Dispositions",
        aggregate_sql=False,
        engine_only=True,
    ),
    _m(
        "disposition_by_agent",
        "Dispositions by Agent",
        "Dispositions",
        aggregate_sql=False,
        engine_only=True,
    ),
    _m(
        "disposition_by_queue",
        "Dispositions by Queue",
        "Dispositions",
        aggregate_sql=False,
        engine_only=True,
    ),
    # Outbound campaigns
    _m("total_dials", "Total Dials", "Outbound", outbound_only=True),
    _m("contacts_reached", "Contacts Reached", "Outbound", outbound_only=True),
    _m("contact_rate", "Contact Rate", "Outbound", outbound_only=True),
    _m("right_party_contacts", "Right Party Contacts", "Outbound", outbound_only=True),
    _m("right_party_contact_rate", "Right Party Contact Rate", "Outbound", outbound_only=True),
    _m("outbound_voicemail_rate", "Outbound Voicemail Rate", "Outbound", outbound_only=True),
    _m("outbound_no_answer_rate", "Outbound No Answer Rate", "Outbound", outbound_only=True),
    _m("list_penetration", "List Penetration", "Outbound", outbound_only=True),
    _m("conversion_rate", "Conversion Rate", "Outbound", outbound_only=True),
    _m("callbacks_set", "Callbacks Set", "Outbound", outbound_only=True),
    _m("dials_per_hour", "Dials per Hour", "Outbound", outbound_only=True),
    _m("avg_outbound_handle_time", "Avg Outbound Handle Time", "Outbound", outbound_only=True),
]

METRIC_BY_ID: Dict[str, MetricDefinition] = {m.id: m for m in METRIC_CATALOG}


def get_metric_label(metric_id: str) -> str:
    return METRIC_BY_ID.get(metric_id, MetricDefinition(metric_id, metric_id.replace("_", " ").title(), "Other")).label


def get_catalog_payload() -> Dict[str, Any]:
    categories: Dict[str, List[Dict[str, Any]]] = {}
    for metric in METRIC_CATALOG:
        categories.setdefault(metric.category, []).append(
            {
                "id": metric.id,
                "label": metric.label,
                "description": metric.description,
                "aggregate_sql": metric.aggregate_sql,
                "engine_only": metric.engine_only,
                "requires_queue_join": metric.requires_queue_join,
                "outbound_only": metric.outbound_only,
                "distribution": metric.distribution,
            }
        )
    return {
        "categories": [
            {"name": name, "metrics": metrics}
            for name, metrics in categories.items()
        ],
        "total_count": len(METRIC_CATALOG),
        "group_by_options": [
            {"id": "summary", "label": "Summary (no grouping)"},
            {"id": "agent", "label": "Agent"},
            {"id": "queue", "label": "Queue"},
            {"id": "channel", "label": "Channel"},
            {"id": "team", "label": "Team"},
            {"id": "disposition", "label": "Disposition"},
            {"id": "campaign", "label": "Campaign"},
            {"id": "date", "label": "Date (daily)"},
            {"id": "week", "label": "Week"},
            {"id": "month", "label": "Month"},
            {"id": "hour", "label": "Hour of day"},
        ],
    }
