from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Literal

MetricUnit = Literal["count", "percent", "seconds", "score", "trend", "distribution", "heatmap", "list"]

CATEGORY_ORDER = [
    "Volume & Traffic",
    "Queue & Service Level",
    "Time & Efficiency",
    "Quality & Abandonment",
    "Agent Performance",
    "Customer Experience",
    "Channel Mix",
    "Dispositions",
    "Trends & Patterns",
    "Outbound Campaigns",
]


@dataclass(frozen=True)
class MetricDefinition:
    id: str
    label: str
    category: str
    description: str = ""
    unit: MetricUnit = "count"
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
    unit: MetricUnit = "count",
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
        unit=unit,
        aggregate_sql=aggregate_sql,
        engine_only=engine_only,
        requires_queue_join=requires_queue_join,
        outbound_only=outbound_only,
        distribution=distribution,
    )


METRIC_CATALOG: List[MetricDefinition] = [
    # Volume & Traffic
    _m("total_interactions", "Total Interactions", "Volume & Traffic", description="All interactions in the selected period."),
    _m("inbound_count", "Inbound Interactions", "Volume & Traffic"),
    _m("outbound_count", "Outbound Interactions", "Volume & Traffic"),
    _m("completed_count", "Completed Interactions", "Volume & Traffic"),
    _m("calls_offered", "Calls Offered", "Volume & Traffic", description="Inbound interactions offered to a queue or agent."),
    _m("calls_answered", "Calls Answered", "Volume & Traffic"),
    _m("unanswered_count", "Unanswered Interactions", "Volume & Traffic", description="Inbound interactions not answered."),
    _m("abandoned_count", "Abandoned Calls", "Volume & Traffic"),
    _m("abandon_rate", "Abandon Rate", "Volume & Traffic", unit="percent", description="Share of interactions abandoned before answer."),
    _m("transfer_count", "Transfers", "Volume & Traffic"),
    _m("transfer_rate", "Transfer Rate", "Volume & Traffic", unit="percent"),
    _m("voicemail_count", "Voicemails", "Volume & Traffic"),
    _m("voicemail_rate", "Voicemail Rate", "Volume & Traffic", unit="percent"),
    _m("repeat_contact_count", "Repeat Contacts", "Volume & Traffic"),
    _m("repeat_contact_rate", "Repeat Contact Rate", "Volume & Traffic", unit="percent"),
    # Queue & Service Level
    _m("answer_rate", "Answer Rate", "Queue & Service Level", unit="percent"),
    _m("sla_met_count", "SLA Met Count", "Queue & Service Level", requires_queue_join=True),
    _m("sla_breached_count", "SLA Breached Count", "Queue & Service Level", requires_queue_join=True),
    _m("service_level", "Service Level %", "Queue & Service Level", unit="percent", requires_queue_join=True),
    _m("sla_compliance", "SLA Compliance %", "Queue & Service Level", unit="percent", requires_queue_join=True),
    _m("throughput_per_hour", "Throughput per Hour", "Queue & Service Level", description="Completed interactions per hour."),
    # Time & Efficiency
    _m("avg_handle_time", "Average Handle Time (AHT)", "Time & Efficiency", unit="seconds", description="Talk + hold + wrap on completed interactions."),
    _m("avg_talk_time", "Average Talk Time (ATT)", "Time & Efficiency", unit="seconds"),
    _m("avg_hold_time", "Average Hold Time", "Time & Efficiency", unit="seconds"),
    _m("avg_wrap_time", "Average Wrap Time (ACW)", "Time & Efficiency", unit="seconds"),
    _m("avg_queue_time", "Average Queue Time", "Time & Efficiency", unit="seconds"),
    _m("avg_speed_of_answer", "Average Speed of Answer (ASA)", "Time & Efficiency", unit="seconds"),
    _m("avg_ring_time", "Average Ring Time", "Time & Efficiency", unit="seconds"),
    _m("longest_wait_time", "Longest Wait Time", "Time & Efficiency", unit="seconds"),
    _m(
        "handle_time_distribution",
        "Handle Time Distribution",
        "Time & Efficiency",
        unit="distribution",
        aggregate_sql=False,
        engine_only=True,
        distribution=True,
    ),
    # Quality & Abandonment
    _m(
        "short_abandoned_count",
        "Short Abandons",
        "Quality & Abandonment",
        description="Abandons within the short-abandon threshold.",
        engine_only=True,
    ),
    _m(
        "true_abandoned_count",
        "True Abandons",
        "Quality & Abandonment",
        description="Abandons exceeding the short-abandon threshold.",
        engine_only=True,
    ),
    _m(
        "true_abandon_rate",
        "True Abandon Rate",
        "Quality & Abandonment",
        unit="percent",
        description="True abandons as a share of offered minus short abandons.",
        engine_only=True,
    ),
    _m("max_abandon_wait", "Max Abandon Wait", "Quality & Abandonment", unit="seconds", engine_only=True),
    # Agent Performance
    _m("agent_occupancy", "Agent Occupancy %", "Agent Performance", unit="percent", aggregate_sql=False, engine_only=True),
    _m("contacts_per_hour", "Contacts per Hour", "Agent Performance"),
    _m("unique_agent_count", "Unique Agents", "Agent Performance", description="Distinct agents handling interactions."),
    _m(
        "avg_interactions_per_agent",
        "Avg Interactions per Agent",
        "Agent Performance",
        description="Total interactions divided by unique agents.",
    ),
    _m("escalation_rate", "Escalation Rate", "Agent Performance", unit="percent"),
    _m("fcr_rate", "First Contact Resolution Rate", "Agent Performance", unit="percent"),
    _m("agent_csat_avg", "Agent CSAT Average", "Agent Performance", unit="score"),
    _m("agent_ranking", "Agent Ranking", "Agent Performance", unit="list", aggregate_sql=False, engine_only=True),
    # Customer Experience
    _m("csat_avg", "CSAT Average", "Customer Experience", unit="score"),
    _m("csat_response_count", "CSAT Responses", "Customer Experience"),
    _m(
        "csat_distribution",
        "CSAT Distribution",
        "Customer Experience",
        unit="distribution",
        aggregate_sql=False,
        engine_only=True,
        distribution=True,
    ),
    _m("nps_avg", "NPS Average", "Customer Experience", unit="score"),
    _m("nps_score", "NPS Score", "Customer Experience", unit="score", aggregate_sql=False, engine_only=True),
    _m("nps_response_count", "NPS Responses", "Customer Experience"),
    _m("nps_promoters", "NPS Promoters", "Customer Experience"),
    _m("nps_passives", "NPS Passives", "Customer Experience"),
    _m("nps_detractors", "NPS Detractors", "Customer Experience"),
    _m("survey_response_rate", "Survey Response Rate", "Customer Experience", unit="percent"),
    _m(
        "repeat_contact_by_queue",
        "Repeat Contacts by Queue",
        "Customer Experience",
        unit="list",
        aggregate_sql=False,
        engine_only=True,
    ),
    _m(
        "repeat_contact_by_channel",
        "Repeat Contacts by Channel",
        "Customer Experience",
        unit="list",
        aggregate_sql=False,
        engine_only=True,
    ),
    # Channel Mix
    _m("voice_count", "Voice Interactions", "Channel Mix"),
    _m("chat_count", "Chat Interactions", "Channel Mix"),
    _m("email_count", "Email Interactions", "Channel Mix"),
    _m("sms_count", "SMS Interactions", "Channel Mix"),
    _m(
        "channel_distribution",
        "Channel Distribution",
        "Channel Mix",
        unit="distribution",
        aggregate_sql=False,
        engine_only=True,
        distribution=True,
    ),
    # Dispositions
    _m(
        "disposition_distribution",
        "Disposition Distribution",
        "Dispositions",
        unit="distribution",
        aggregate_sql=False,
        engine_only=True,
        distribution=True,
    ),
    _m("top_dispositions", "Top Dispositions", "Dispositions", unit="list", aggregate_sql=False, engine_only=True),
    _m("disposition_by_agent", "Dispositions by Agent", "Dispositions", unit="list", aggregate_sql=False, engine_only=True),
    _m("disposition_by_queue", "Dispositions by Queue", "Dispositions", unit="list", aggregate_sql=False, engine_only=True),
    # Trends & Patterns
    _m("volume_trend", "Volume Trend", "Trends & Patterns", unit="trend", aggregate_sql=False, engine_only=True),
    _m("aht_trend", "AHT Trend", "Trends & Patterns", unit="trend", aggregate_sql=False, engine_only=True),
    _m("abandon_rate_trend", "Abandon Rate Trend", "Trends & Patterns", unit="trend", aggregate_sql=False, engine_only=True),
    _m("sla_trend", "Service Level Trend", "Trends & Patterns", unit="trend", aggregate_sql=False, engine_only=True, requires_queue_join=True),
    _m("csat_trend", "CSAT Trend", "Trends & Patterns", unit="trend", aggregate_sql=False, engine_only=True),
    _m("fcr_trend", "FCR Trend", "Trends & Patterns", unit="trend", aggregate_sql=False, engine_only=True),
    _m("repeat_contact_rate_trend", "Repeat Contact Rate Trend", "Trends & Patterns", unit="trend", aggregate_sql=False, engine_only=True),
    _m("volume_heatmap", "Volume Heatmap", "Trends & Patterns", unit="heatmap", aggregate_sql=False, engine_only=True),
    _m("aht_heatmap", "AHT Heatmap", "Trends & Patterns", unit="heatmap", aggregate_sql=False, engine_only=True),
    _m("abandon_heatmap", "Abandon Rate Heatmap", "Trends & Patterns", unit="heatmap", aggregate_sql=False, engine_only=True),
    # Outbound Campaigns
    _m("total_dials", "Total Dials", "Outbound Campaigns", outbound_only=True),
    _m("contacts_reached", "Contacts Reached", "Outbound Campaigns", outbound_only=True),
    _m("contact_rate", "Contact Rate", "Outbound Campaigns", unit="percent", outbound_only=True),
    _m("right_party_contacts", "Right Party Contacts", "Outbound Campaigns", outbound_only=True),
    _m("right_party_contact_rate", "Right Party Contact Rate", "Outbound Campaigns", unit="percent", outbound_only=True),
    _m("outbound_voicemail_rate", "Outbound Voicemail Rate", "Outbound Campaigns", unit="percent", outbound_only=True),
    _m("outbound_no_answer_rate", "Outbound No Answer Rate", "Outbound Campaigns", unit="percent", outbound_only=True),
    _m("outbound_busy_rate", "Outbound Busy Rate", "Outbound Campaigns", unit="percent", outbound_only=True),
    _m("outbound_invalid_number_rate", "Outbound Invalid Number Rate", "Outbound Campaigns", unit="percent", outbound_only=True),
    _m("outbound_network_failure_rate", "Outbound Network Failure Rate", "Outbound Campaigns", unit="percent", outbound_only=True),
    _m("outbound_no_answer_count", "Outbound No Answer", "Outbound Campaigns", outbound_only=True),
    _m("outbound_busy_count", "Outbound Busy", "Outbound Campaigns", outbound_only=True),
    _m("outbound_invalid_number_count", "Outbound Invalid Number", "Outbound Campaigns", outbound_only=True),
    _m("outbound_network_failure_count", "Outbound Network Failure", "Outbound Campaigns", outbound_only=True),
    _m("outbound_not_dialled_count", "Outbound Not Dialled", "Outbound Campaigns", outbound_only=True),
    _m("list_penetration", "List Penetration", "Outbound Campaigns", unit="percent", outbound_only=True),
    _m("conversion_rate", "Conversion Rate", "Outbound Campaigns", unit="percent", outbound_only=True),
    _m("callbacks_set", "Callbacks Set", "Outbound Campaigns", outbound_only=True),
    _m("dials_per_hour", "Dials per Hour", "Outbound Campaigns", outbound_only=True),
    _m("avg_outbound_handle_time", "Avg Outbound Handle Time", "Outbound Campaigns", unit="seconds", outbound_only=True),
]

METRIC_BY_ID: Dict[str, MetricDefinition] = {m.id: m for m in METRIC_CATALOG}


def get_metric_label(metric_id: str) -> str:
    return METRIC_BY_ID.get(metric_id, MetricDefinition(metric_id, metric_id.replace("_", " ").title(), "Other")).label


def get_metric_unit(metric_id: str) -> MetricUnit:
    return METRIC_BY_ID.get(metric_id, MetricDefinition(metric_id, metric_id.replace("_", " ").title(), "Other")).unit


def get_catalog_payload() -> Dict[str, Any]:
    from app.metrics.compatibility import catalog_entry_tags, compatibility_payload

    categories: Dict[str, List[Dict[str, Any]]] = {}
    for metric in METRIC_CATALOG:
        categories.setdefault(metric.category, []).append(
            {
                "id": metric.id,
                "label": metric.label,
                "description": metric.description,
                "unit": metric.unit,
                "aggregate_sql": metric.aggregate_sql,
                "engine_only": metric.engine_only,
                "requires_queue_join": metric.requires_queue_join,
                "outbound_only": metric.outbound_only,
                "distribution": metric.distribution,
                "report_tags": catalog_entry_tags(metric.id),
            }
        )

    ordered_categories = []
    for name in CATEGORY_ORDER:
        if name in categories:
            ordered_categories.append({"name": name, "metrics": categories[name]})
    for name, metrics in categories.items():
        if name not in CATEGORY_ORDER:
            ordered_categories.append({"name": name, "metrics": metrics})

    return {
        "categories": ordered_categories,
        "total_count": len(METRIC_CATALOG),
        "compatibility": compatibility_payload(),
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
        "trend_interval_options": [
            {"id": "30min", "label": "30 minutes"},
            {"id": "hour", "label": "Hour"},
            {"id": "day", "label": "Day"},
            {"id": "week", "label": "Week"},
        ],
    }
