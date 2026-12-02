from __future__ import annotations

from typing import Any, Dict, Iterable, List, Optional, Set, Tuple

from app.metrics.catalog import METRIC_BY_ID, MetricDefinition

# Reporting families used to prevent mathematically or logically incompatible combinations.
INTERVAL = "interval"
PERIOD_AGGREGATE = "period_aggregate"
QUEUE_LEVEL = "queue_level"
AGENT_LEVEL = "agent_level"
FCR_LOOKBACK = "fcr_lookback"
OPERATIONAL = "operational"
INBOUND = "inbound"
OUTBOUND = "outbound"
VOICE = "voice"
DIGITAL = "digital"

INCOMPATIBLE_PAIRS: Tuple[Tuple[str, str], ...] = (
    (INTERVAL, PERIOD_AGGREGATE),
    (QUEUE_LEVEL, AGENT_LEVEL),
    (FCR_LOOKBACK, OPERATIONAL),
    (INBOUND, OUTBOUND),
    (VOICE, DIGITAL),
)

FAMILY_LABELS: Dict[str, str] = {
    INTERVAL: "Interval-based (intraday chunks)",
    PERIOD_AGGREGATE: "Period aggregate (daily/monthly weighted totals)",
    QUEUE_LEVEL: "Queue-level (customer journey)",
    AGENT_LEVEL: "Agent-level (individual performance)",
    FCR_LOOKBACK: "FCR / lookback quality (7–30 day observation)",
    OPERATIONAL: "Real-time operational efficiency",
    INBOUND: "Inbound volume & service",
    OUTBOUND: "Outbound dialler performance",
    VOICE: "Voice channel durations",
    DIGITAL: "Digital channel (chat/email/SMS)",
}

PAIR_EXPLANATIONS: Dict[Tuple[str, str], str] = {
    (INTERVAL, PERIOD_AGGREGATE): (
        "Interval metrics isolate performance into strict time chunks, while aggregate metrics "
        "calculate weighted averages over the full reporting period. Combining them produces "
        "mathematically incorrect totals."
    ),
    (QUEUE_LEVEL, AGENT_LEVEL): (
        "Queue metrics track the customer journey while agent metrics track individual "
        "performance. Multi-queue routing and transfers cause duplicate counts when combined."
    ),
    (FCR_LOOKBACK, OPERATIONAL): (
        "FCR requires a long observation window to verify non-recurrence, while operational "
        "metrics measure immediate interaction efficiency within the selected period."
    ),
    (INBOUND, OUTBOUND): (
        "Inbound relies on customer-driven arrivals while outbound uses paced dialler attempts. "
        "Combining them skews occupancy, penetration, and capacity metrics."
    ),
    (VOICE, DIGITAL): (
        "Voice agents handle one interaction at a time while digital agents may handle multiple "
        "sessions. Blending their duration metrics produces distorted productivity figures."
    ),
}

INTERVAL_METRICS = frozenset(
    {
        "volume_trend",
        "aht_trend",
        "abandon_rate_trend",
        "sla_trend",
        "csat_trend",
        "fcr_trend",
        "repeat_contact_rate_trend",
        "volume_heatmap",
        "aht_heatmap",
        "abandon_heatmap",
    }
)

QUEUE_METRICS = frozenset(
    {
        "calls_offered",
        "calls_answered",
        "answer_rate",
        "abandon_rate",
        "abandoned_count",
        "unanswered_count",
        "service_level",
        "sla_compliance",
        "sla_met_count",
        "sla_breached_count",
        "avg_speed_of_answer",
        "avg_queue_time",
        "longest_wait_time",
        "true_abandon_rate",
        "true_abandoned_count",
        "short_abandoned_count",
        "max_abandon_wait",
        "repeat_contact_by_queue",
        "disposition_by_queue",
        "sla_trend",
        "abandon_rate_trend",
    }
)

AGENT_METRICS = frozenset(
    {
        "agent_occupancy",
        "agent_ranking",
        "agent_csat_avg",
        "contacts_per_hour",
        "unique_agent_count",
        "avg_interactions_per_agent",
        "escalation_rate",
        "disposition_by_agent",
    }
)

FCR_METRICS = frozenset(
    {
        "fcr_rate",
        "fcr_trend",
        "repeat_contact_count",
        "repeat_contact_rate",
        "repeat_contact_rate_trend",
        "repeat_contact_by_queue",
        "repeat_contact_by_channel",
    }
)

OPERATIONAL_METRICS = frozenset(
    {
        "avg_speed_of_answer",
        "avg_handle_time",
        "avg_talk_time",
        "avg_hold_time",
        "avg_wrap_time",
        "avg_ring_time",
        "throughput_per_hour",
        "contacts_per_hour",
        "longest_wait_time",
        "completed_count",
        "handle_time_distribution",
        "aht_trend",
        "aht_heatmap",
    }
)

INBOUND_METRICS = frozenset(
    {
        "inbound_count",
        "calls_offered",
        "calls_answered",
        "unanswered_count",
        "abandoned_count",
        "abandon_rate",
        "answer_rate",
        "service_level",
        "sla_compliance",
        "sla_met_count",
        "sla_breached_count",
        "avg_speed_of_answer",
        "avg_queue_time",
        "true_abandon_rate",
        "true_abandoned_count",
        "short_abandoned_count",
        "max_abandon_wait",
        "voicemail_count",
        "voicemail_rate",
    }
)

VOICE_METRICS = frozenset(
    {
        "avg_talk_time",
        "avg_ring_time",
        "voice_count",
        "voicemail_count",
        "voicemail_rate",
    }
)

DIGITAL_METRICS = frozenset(
    {
        "chat_count",
        "email_count",
        "sms_count",
    }
)

INTERVAL_GROUP_BYS = frozenset({"hour"})
PERIOD_GROUP_BYS = frozenset({"date", "week", "month"})
AGENT_GROUP_BYS = frozenset({"agent"})
QUEUE_GROUP_BYS = frozenset({"queue"})
OUTBOUND_GROUP_BYS = frozenset({"campaign"})


def _pair_key(left: str, right: str) -> Tuple[str, str]:
    return tuple(sorted((left, right)))


def tags_for_metric(metric_id: str, definition: Optional[MetricDefinition] = None) -> Set[str]:
    metric = definition or METRIC_BY_ID.get(metric_id)
    if metric is None:
        return {PERIOD_AGGREGATE}

    tags: Set[str] = set()

    if metric_id in INTERVAL_METRICS or metric.unit in ("trend", "heatmap"):
        tags.add(INTERVAL)
    else:
        tags.add(PERIOD_AGGREGATE)

    if metric.outbound_only or metric_id in {
        "outbound_count",
        "total_dials",
        "contacts_reached",
        "contact_rate",
        "right_party_contacts",
        "right_party_contact_rate",
        "outbound_voicemail_rate",
        "outbound_no_answer_rate",
        "outbound_busy_rate",
        "outbound_invalid_number_rate",
        "outbound_network_failure_rate",
        "outbound_no_answer_count",
        "outbound_busy_count",
        "outbound_invalid_number_count",
        "outbound_network_failure_count",
        "outbound_not_dialled_count",
        "list_penetration",
        "conversion_rate",
        "callbacks_set",
        "dials_per_hour",
        "avg_outbound_handle_time",
    }:
        tags.add(OUTBOUND)
    elif metric_id in INBOUND_METRICS or metric.requires_queue_join:
        tags.add(INBOUND)

    if metric.requires_queue_join or metric_id in QUEUE_METRICS:
        tags.add(QUEUE_LEVEL)
    if metric_id in AGENT_METRICS:
        tags.add(AGENT_LEVEL)

    if metric_id in FCR_METRICS:
        tags.add(FCR_LOOKBACK)
    if metric_id in OPERATIONAL_METRICS:
        tags.add(OPERATIONAL)

    if metric_id in VOICE_METRICS:
        tags.add(VOICE)
    if metric_id in DIGITAL_METRICS:
        tags.add(DIGITAL)

    return tags


def _tags_conflict(left: Set[str], right: Set[str]) -> Optional[Dict[str, str]]:
    for a, b in INCOMPATIBLE_PAIRS:
        if a in left and b in right:
            return {
                "family_a": a,
                "family_b": b,
                "label_a": FAMILY_LABELS[a],
                "label_b": FAMILY_LABELS[b],
                "explanation": PAIR_EXPLANATIONS.get(_pair_key(a, b), "These reporting families cannot be combined."),
            }
    return None


def validate_report_selection(
    metric_ids: Iterable[str],
    *,
    group_by: Optional[str] = None,
) -> List[Dict[str, Any]]:
    metrics = [metric_id for metric_id in metric_ids if metric_id in METRIC_BY_ID]
    issues: List[Dict[str, Any]] = []

    tag_map = {metric_id: tags_for_metric(metric_id) for metric_id in metrics}
    all_tags: Set[str] = set().union(*tag_map.values()) if tag_map else set()

    for i, left_id in enumerate(metrics):
        for right_id in metrics[i + 1 :]:
            conflict = _tags_conflict(tag_map[left_id], tag_map[right_id])
            if conflict:
                issues.append(
                    {
                        "code": "metric_family_conflict",
                        "metric_a": left_id,
                        "metric_b": right_id,
                        "label_a": METRIC_BY_ID[left_id].label,
                        "label_b": METRIC_BY_ID[right_id].label,
                        **conflict,
                    }
                )

    normalized_group_by = group_by if group_by not in (None, "summary") else "summary"

    if normalized_group_by in INTERVAL_GROUP_BYS and PERIOD_AGGREGATE in all_tags:
        issues.append(
            {
                "code": "group_by_interval_conflict",
                "group_by": normalized_group_by,
                "explanation": (
                    "Grouping by hour requires interval-based metrics only. "
                    "Remove period aggregate KPIs such as monthly Service Level or weighted AHT."
                ),
            }
        )
    if normalized_group_by in PERIOD_GROUP_BYS and INTERVAL in all_tags:
        issues.append(
            {
                "code": "group_by_period_conflict",
                "group_by": normalized_group_by,
                "explanation": (
                    "Daily, weekly, and monthly grouping cannot include interval or heatmap "
                    "metrics. Use Summary with the interval control instead."
                ),
            }
        )

    if normalized_group_by in AGENT_GROUP_BYS and QUEUE_LEVEL in all_tags:
        issues.append(
            {
                "code": "group_by_agent_queue_metrics",
                "group_by": normalized_group_by,
                "explanation": (
                    "Agent grouping cannot be used with queue-level metrics. "
                    "Queue abandonment and SLA track the customer journey, not individual agents."
                ),
            }
        )
    if normalized_group_by in QUEUE_GROUP_BYS and AGENT_LEVEL in all_tags:
        issues.append(
            {
                "code": "group_by_queue_agent_metrics",
                "group_by": normalized_group_by,
                "explanation": (
                    "Queue grouping cannot be used with agent-level metrics such as occupancy or "
                    "agent ranking because transfers create duplicate attribution."
                ),
            }
        )

    if normalized_group_by in OUTBOUND_GROUP_BYS and INBOUND in all_tags and OUTBOUND not in all_tags:
        issues.append(
            {
                "code": "group_by_campaign_inbound",
                "group_by": normalized_group_by,
                "explanation": "Campaign grouping is only compatible with outbound dialler metrics.",
            }
        )
    if normalized_group_by in OUTBOUND_GROUP_BYS and OUTBOUND in all_tags and INBOUND in all_tags:
        issues.append(
            {
                "code": "group_by_campaign_mixed_direction",
                "group_by": normalized_group_by,
                "explanation": "Campaign reports must use outbound metrics only.",
            }
        )

    return issues


def can_add_metric(
    selected_metric_ids: Iterable[str],
    candidate_id: str,
    *,
    group_by: Optional[str] = None,
) -> Tuple[bool, Optional[str]]:
    if candidate_id not in METRIC_BY_ID:
        return False, "Unknown metric."

    trial = list(selected_metric_ids)
    if candidate_id in trial:
        return True, None
    trial.append(candidate_id)
    issues = validate_report_selection(trial, group_by=group_by)
    if not issues:
        return True, None

    first = issues[0]
    if first["code"] == "metric_family_conflict":
        return (
            False,
            f"Cannot combine {first['label_a']} with {first['label_b']}. {first['explanation']}",
        )
    return False, first.get("explanation", "This metric is incompatible with the current report selection.")


def compatibility_payload() -> Dict[str, Any]:
    return {
        "families": FAMILY_LABELS,
        "incompatible_pairs": [list(pair) for pair in INCOMPATIBLE_PAIRS],
        "pair_explanations": {
            f"{a}|{b}": PAIR_EXPLANATIONS.get(_pair_key(a, b), "")
            for a, b in INCOMPATIBLE_PAIRS
        },
    }


def catalog_entry_tags(metric_id: str) -> List[str]:
    return sorted(tags_for_metric(metric_id))
