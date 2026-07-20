from app.services.report_service import (
    _format_report_number,
    _format_report_row,
    _report_column_header,
)


def test_format_report_number_rounds_to_two_decimals():
    assert _format_report_number(12.3456) == 12.35
    assert _format_report_number(10) == 10.0
    assert _format_report_number(None) is None
    assert _format_report_number("8.876") == 8.88


def test_format_report_row_rounds_numeric_fields():
    row = _format_report_row(
        {
            "agent_name": "Alex",
            "abandon_rate": 12.3456,
            "total_interactions": 42,
        }
    )
    assert row["agent_name"] == "Alex"
    assert row["abandon_rate"] == 12.35
    assert row["total_interactions"] == 42.0


def test_report_column_header_includes_unit():
    header = _report_column_header("abandon_rate", ["abandon_rate"])
    assert header == "Abandon Rate (%)"

    previous = _report_column_header("abandon_rate_previous", ["abandon_rate"])
    assert previous == "Abandon Rate (%) (Previous)"

    change = _report_column_header("abandon_rate_change_pct", ["abandon_rate"])
    assert change == "Abandon Rate Change (%)"


def test_report_column_header_for_interval_label_column():
    header = _report_column_header("Abandon Rate", ["abandon_rate"])
    assert header == "Abandon Rate (%)"
