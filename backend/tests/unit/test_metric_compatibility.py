"""Unit tests for report metric/KPI compatibility rules."""

from __future__ import annotations

import pytest

from app.metrics.compatibility import (
    can_add_metric,
    tags_for_metric,
    validate_report_selection,
)


@pytest.mark.parametrize(
    ("metric_a", "metric_b"),
    [
        ("sla_trend", "service_level"),
        ("volume_heatmap", "avg_handle_time"),
    ],
)
def test_interval_vs_period_aggregate_conflict(metric_a: str, metric_b: str) -> None:
    issues = validate_report_selection([metric_a, metric_b], group_by="summary")
    assert any(issue["code"] == "metric_family_conflict" for issue in issues)
    assert not can_add_metric([metric_a], metric_b)[0]


def test_queue_vs_agent_level_conflict() -> None:
    issues = validate_report_selection(["abandon_rate", "agent_occupancy"], group_by="summary")
    assert any(issue["code"] == "metric_family_conflict" for issue in issues)


def test_fcr_vs_operational_conflict() -> None:
    issues = validate_report_selection(["fcr_rate", "avg_speed_of_answer"], group_by="summary")
    assert any(issue["code"] == "metric_family_conflict" for issue in issues)


def test_inbound_vs_outbound_conflict() -> None:
    issues = validate_report_selection(["service_level", "total_dials"], group_by="summary")
    assert any(issue["code"] == "metric_family_conflict" for issue in issues)


def test_voice_vs_digital_conflict() -> None:
    issues = validate_report_selection(["avg_talk_time", "chat_count"], group_by="summary")
    assert any(issue["code"] == "metric_family_conflict" for issue in issues)


def test_group_by_hour_rejects_period_aggregates() -> None:
    issues = validate_report_selection(["service_level", "avg_handle_time"], group_by="hour")
    assert any(issue["code"] == "group_by_interval_conflict" for issue in issues)


def test_group_by_date_rejects_interval_metrics() -> None:
    issues = validate_report_selection(["volume_trend", "calls_offered"], group_by="date")
    assert any(issue["code"] == "group_by_period_conflict" for issue in issues)


def test_group_by_summary_allows_interval_metrics() -> None:
    issues = validate_report_selection(
        ["volume_trend", "sla_trend", "volume_heatmap"],
        group_by="summary",
    )
    assert not any(issue["code"] == "group_by_period_conflict" for issue in issues)


def test_group_by_agent_rejects_queue_metrics() -> None:
    issues = validate_report_selection(["service_level", "avg_handle_time"], group_by="agent")
    assert any(issue["code"] == "group_by_agent_queue_metrics" for issue in issues)


def test_group_by_queue_rejects_agent_metrics() -> None:
    issues = validate_report_selection(["agent_occupancy", "total_interactions"], group_by="queue")
    assert any(issue["code"] == "group_by_queue_agent_metrics" for issue in issues)


def test_compatible_queue_sla_selection() -> None:
    issues = validate_report_selection(
        ["calls_offered", "service_level", "avg_speed_of_answer"],
        group_by="queue",
    )
    assert issues == []


def test_compatible_outbound_campaign_selection() -> None:
    issues = validate_report_selection(
        ["total_dials", "contact_rate", "conversion_rate"],
        group_by="campaign",
    )
    assert issues == []


def test_agent_occupancy_not_tagged_inbound() -> None:
    tags = tags_for_metric("agent_occupancy")
    assert "inbound" not in tags
    assert "agent_level" in tags
