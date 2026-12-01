"""PDF export row limit: truncation is visible, never silent."""
from __future__ import annotations

from datetime import datetime, timezone

import pytest


@pytest.fixture
def render(monkeypatch):
    import weasyprint

    import app.services.report_service as rs

    captured = {}
    real_html = weasyprint.HTML

    def spy(*args, **kwargs):
        captured["html"] = kwargs.get("string")
        return real_html(*args, **kwargs)

    monkeypatch.setattr(weasyprint, "HTML", spy)

    def _render(rows):
        content, media_type, _ = rs._export_pdf_bytes(
            rows,
            filename_base="Agents",
            tenant_name="Acme",
            date_from=datetime(2026, 3, 23, tzinfo=timezone.utc),
            date_to=datetime(2026, 3, 24, tzinfo=timezone.utc),
            report_metrics=["total_interactions"],
        )
        assert media_type == "application/pdf" and content[0].startswith(b"%PDF-")
        return captured["html"]

    return rs, _render


def _rows(n):
    return [{"agent_id": f"agent-{i:03d}", "total_interactions": i} for i in range(n)]


def test_more_than_50_rows_are_rendered(render):
    _, r = render
    html = r(_rows(120))
    assert "agent-119" in html
    assert "Showing the first" not in html


def test_rows_over_the_cap_are_truncated_with_a_note(render, monkeypatch):
    rs, r = render
    monkeypatch.setattr(rs, "PDF_MAX_ROWS", 5)
    html = r(_rows(8))
    assert "agent-004" in html and "agent-005" not in html
    assert "Showing the first 5 of 8 rows" in html
    assert "CSV or Excel" in html


def test_metric_value_layout_is_capped_too(render, monkeypatch):
    rs, r = render
    monkeypatch.setattr(rs, "PDF_MAX_ROWS", 2)
    html = r([{"metric": f"m{i}", "value": i} for i in range(3)])
    assert "m1" in html and "m2" not in html
    assert "Showing the first 2 of 3 rows" in html
