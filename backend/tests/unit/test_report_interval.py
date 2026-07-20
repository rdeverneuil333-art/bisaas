from __future__ import annotations

from datetime import datetime, timezone

from app.services.report_service import (
    build_chart_config,
    flatten_interval_report_data,
)


def _report(metrics: list[str], *, trend_interval: str | None = "hour"):
    class _Report:
        config = {
            "metrics": metrics,
            "group_by": None,
            "trend_interval": trend_interval,
        }

    return _Report()


def test_flatten_trend_buckets_to_table_rows() -> None:
    raw = [
        {
            "metric": "volume_trend",
            "value": {
                "interval": "hour",
                "buckets": [
                    {"key": "2026-03-17T10:00:00", "value": 12},
                    {"key": "2026-03-17T11:00:00", "value": 8},
                ],
            },
        },
        {
            "metric": "sla_trend",
            "value": {
                "interval": "hour",
                "buckets": [
                    {"key": "2026-03-17T10:00:00", "value": 82.5},
                    {"key": "2026-03-17T11:00:00", "value": 79.0},
                ],
            },
        },
    ]

    rows = flatten_interval_report_data(["volume_trend", "sla_trend"], raw)

    assert len(rows) == 2
    assert rows[0]["bucket"] == "2026-03-17T10:00:00"
    assert rows[0]["Volume Trend"] == 12
    assert rows[0]["Service Level Trend"] == 82.5


def test_flatten_heatmap_to_day_hour_rows() -> None:
    raw = [
        {
            "metric": "volume_heatmap",
            "value": {
                "day_of_week": list(range(7)),
                "hour_of_day": list(range(24)),
                "values": [[0] * 24 for _ in range(7)],
            },
        }
    ]
    raw[0]["value"]["values"][1][9] = 15

    rows = flatten_interval_report_data(["volume_heatmap"], raw)

    assert any(row["day"] == "Tue" and row["hour"] == 9 and row["value"] == 15 for row in rows)


def test_build_trend_line_chart_from_buckets() -> None:
    report = _report(["volume_trend", "sla_trend"], trend_interval="30min")
    raw = [
        {
            "metric": "volume_trend",
            "value": {
                "interval": "30min",
                "buckets": [{"key": "2026-03-17T10:00:00", "value": 4}],
            },
        },
        {
            "metric": "sla_trend",
            "value": {
                "interval": "30min",
                "buckets": [{"key": "2026-03-17T10:00:00", "value": 90.0}],
            },
        },
    ]
    date_from = datetime(2026, 3, 17, tzinfo=timezone.utc)
    date_to = datetime(2026, 3, 18, tzinfo=timezone.utc)

    chart = build_chart_config(report, raw, date_from, date_to)

    assert chart is not None
    assert chart["chart_type"] == "line"
    assert len(chart["data"]) == 2
    assert all("timestamp" in point and "value" in point for point in chart["data"])
    assert "30 minutes" in chart["subtitle"]
