from __future__ import annotations

from app.metrics.catalog import CATEGORY_ORDER, METRIC_BY_ID, METRIC_CATALOG, get_catalog_payload


def test_metric_catalog_covers_contact_centre_kpis():
    ids = {metric.id for metric in METRIC_CATALOG}
    required = {
        "total_interactions",
        "abandon_rate",
        "true_abandon_rate",
        "service_level",
        "avg_handle_time",
        "avg_speed_of_answer",
        "fcr_rate",
        "csat_avg",
        "nps_score",
        "volume_trend",
        "channel_distribution",
        "voice_count",
        "unique_agent_count",
    }
    assert required.issubset(ids)
    assert len(METRIC_CATALOG) >= 80


def test_catalog_payload_is_ordered_and_includes_units():
    payload = get_catalog_payload()
    names = [category["name"] for category in payload["categories"]]
    assert names[: len(CATEGORY_ORDER)] == CATEGORY_ORDER
    assert payload["total_count"] == len(METRIC_CATALOG)
    sample = payload["categories"][0]["metrics"][0]
    assert "unit" in sample
    assert METRIC_BY_ID[sample["id"]].label == sample["label"]
