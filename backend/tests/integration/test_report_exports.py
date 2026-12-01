"""CSV / XLSX / PDF report exports (/api/v1/reports/{id}/export)."""
from __future__ import annotations

import csv
import io
import socket
import threading

import pytest
from openpyxl import load_workbook

from app.services.report_service import _report_column_header

pytestmark = pytest.mark.anyio

DAY = {"date_from": "2026-03-23T00:00:00+00:00", "date_to": "2026-03-24T00:00:00+00:00"}
BY_AGENT = {"metrics": ["total_interactions", "avg_handle_time"], "group_by": "agent", "date_range": DAY}


def _hdr(key: str, metrics=None) -> str:
    """Human-readable column header the exporter writes for a raw column key."""
    return _report_column_header(key, metrics if metrics is not None else BY_AGENT["metrics"])


AGENT_ID, AGENT_NAME, TOTAL, AHT = (_hdr(k) for k in ("agent_id", "agent_name", "total_interactions", "avg_handle_time"))


@pytest.fixture
async def export_ctx(factory):
    t = await factory.tenant(name="Acme Contact Centre")
    c = await factory.connector(t)
    await factory.interaction(t, c, agent_id="ag-1", agent_name="Alice")
    await factory.interaction(t, c, agent_id="ag-1", agent_name="Alice", abandoned=True)
    await factory.interaction(t, c, agent_id="ag-2", agent_name="Bob")
    analyst = await factory.user(t, role="analyst")
    viewer = await factory.user(t, role="viewer")
    headers = await factory.auth(analyst)
    return dict(tenant=t, headers=headers, viewer_headers=await factory.auth(viewer))


async def _create(client, headers, name="Agent volume", config=None) -> str:
    res = await client.post("/api/v1/reports", json={"name": name, "config": config or BY_AGENT}, headers=headers)
    assert res.status_code == 200, res.text
    return res.json()["report_id"]


async def _export(client, headers, rid, fmt):
    return await client.get(f"/api/v1/reports/{rid}/export", params={"format": fmt}, headers=headers)


async def test_csv_export_matches_report_data(client, export_ctx):
    h = export_ctx["headers"]
    rid = await _create(client, h)
    res = await _export(client, h, rid, "csv")
    assert res.status_code == 200
    assert res.headers["content-type"].startswith("text/csv")
    assert res.headers["content-disposition"].startswith("attachment;")
    assert f"_{rid}.csv" in res.headers["content-disposition"]

    rows = list(csv.DictReader(io.StringIO(res.text)))
    assert list(rows[0].keys()) == [AGENT_ID, AGENT_NAME, TOTAL, AHT]
    by_agent = {r[AGENT_ID]: r for r in rows}
    assert float(by_agent["ag-1"][TOTAL]) == 2
    assert by_agent["ag-1"][AGENT_NAME] == "Alice"
    assert float(by_agent["ag-2"][TOTAL]) == 1

    # Same numbers as the JSON run endpoint.
    run = (await client.post(f"/api/v1/reports/{rid}/run", headers=h)).json()["data"]
    assert {r["agent_id"]: r["total_interactions"] for r in run} == {"ag-1": 2, "ag-2": 1}
    run_aht = {r["agent_id"]: r["avg_handle_time"] for r in run}
    for agent, row in by_agent.items():
        assert float(row[AHT]) == pytest.approx(float(run_aht[agent]))


async def test_csv_export_with_no_rows_has_header_only(client, export_ctx):
    h = export_ctx["headers"]
    empty_range = {"date_from": "2020-01-01T00:00:00+00:00", "date_to": "2020-01-02T00:00:00+00:00"}
    rid = await _create(client, h, config={**BY_AGENT, "date_range": empty_range})
    res = await _export(client, h, rid, "csv")
    assert res.status_code == 200
    assert res.text.strip().splitlines() == [f"{_hdr('metric')},{_hdr('value')}"]


async def test_csv_export_summary_row(client, export_ctx):
    h = export_ctx["headers"]
    rid = await _create(client, h, config={"metrics": ["total_interactions", "avg_speed_of_answer"], "date_range": DAY})
    metrics = ["total_interactions", "avg_speed_of_answer"]
    rows = list(csv.DictReader(io.StringIO((await _export(client, h, rid, "csv")).text)))
    assert len(rows) == 1
    assert float(rows[0][_hdr("total_interactions", metrics)]) == 3
    assert float(rows[0][_hdr("avg_speed_of_answer", metrics)]) == 10


async def test_csv_export_escapes_commas_and_quotes(client, factory, export_ctx):
    t = export_ctx["tenant"]
    c = await factory.connector(t)
    await factory.interaction(t, c, agent_id="ag-3", agent_name='Smith, "JJ"')
    h = export_ctx["headers"]
    rid = await _create(client, h)
    rows = list(csv.DictReader(io.StringIO((await _export(client, h, rid, "csv")).text)))
    assert {r[AGENT_NAME] for r in rows} >= {'Smith, "JJ"'}


async def test_xlsx_export_matches_report_data(client, export_ctx):
    h = export_ctx["headers"]
    rid = await _create(client, h)
    res = await _export(client, h, rid, "xlsx")
    assert res.status_code == 200
    assert res.headers["content-type"] == "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    wb = load_workbook(io.BytesIO(res.content))
    ws = wb["Report"]
    values = list(ws.iter_rows(values_only=True))
    assert values[0] == (AGENT_ID, AGENT_NAME, TOTAL, AHT)
    by_agent = {row[0]: row for row in values[1:]}
    assert by_agent["ag-1"][2] == 2
    assert by_agent["ag-2"][2] == 1


async def test_xlsx_export_with_no_rows(client, export_ctx):
    h = export_ctx["headers"]
    empty_range = {"date_from": "2020-01-01T00:00:00+00:00", "date_to": "2020-01-02T00:00:00+00:00"}
    rid = await _create(client, h, config={**BY_AGENT, "date_range": empty_range})
    wb = load_workbook(io.BytesIO((await _export(client, h, rid, "xlsx")).content))
    assert list(wb["Report"].iter_rows(values_only=True)) == [("No data",)]


async def test_pdf_export_is_a_pdf_with_tenant_name(client, export_ctx, monkeypatch):
    import weasyprint

    captured = {}
    real_html = weasyprint.HTML

    def spy(*args, **kwargs):
        captured["html"] = kwargs.get("string")
        return real_html(*args, **kwargs)

    monkeypatch.setattr(weasyprint, "HTML", spy)
    h = export_ctx["headers"]
    rid = await _create(client, h)
    res = await _export(client, h, rid, "pdf")
    assert res.status_code == 200
    assert res.headers["content-type"] == "application/pdf"
    assert res.content.startswith(b"%PDF-")
    assert "Acme Contact Centre" in captured["html"]
    assert "Alice" in captured["html"] and "Bob" in captured["html"]
    assert "data:image/png;base64," in captured["html"]  # chart rendered


async def test_export_requires_analyst_or_above(client, export_ctx):
    rid = await _create(client, export_ctx["headers"])
    for fmt in ("csv", "xlsx", "pdf"):
        assert (await _export(client, export_ctx["viewer_headers"], rid, fmt)).status_code == 403


async def test_export_rejects_unknown_format(client, export_ctx):
    rid = await _create(client, export_ctx["headers"])
    assert (await _export(client, export_ctx["headers"], rid, "docx")).status_code == 422


async def test_export_unauthenticated_is_401(client, export_ctx):
    rid = await _create(client, export_ctx["headers"])
    assert (await client.get(f"/api/v1/reports/{rid}/export", params={"format": "csv"})).status_code == 401


async def test_export_with_non_latin1_report_name(client, export_ctx):
    h = export_ctx["headers"]
    rid = await _create(client, h, name="Daily 📞 report")
    res = await _export(client, h, rid, "csv")
    assert res.status_code == 200


async def test_export_filename_is_quoted(client, export_ctx):
    from email.message import Message

    h = export_ctx["headers"]
    rid = await _create(client, h, name="Sales; Q1")
    res = await _export(client, h, rid, "csv")
    msg = Message()
    msg["content-disposition"] = res.headers["content-disposition"]
    assert msg.get_filename() == f"Sales; Q1_{rid}.csv"


async def test_pdf_export_does_not_fetch_urls_from_report_name(client, export_ctx):
    srv = socket.socket()
    srv.bind(("127.0.0.1", 0))
    srv.listen(1)
    srv.settimeout(3)
    port = srv.getsockname()[1]
    hits: list[bytes] = []

    def accept():
        try:
            conn, _ = srv.accept()
            hits.append(conn.recv(200))
            conn.close()
        except OSError:
            pass

    thread = threading.Thread(target=accept)
    thread.start()
    h = export_ctx["headers"]
    rid = await _create(client, h, name=f"<img src='http://127.0.0.1:{port}/ssrf-probe'>")
    res = await _export(client, h, rid, "pdf")
    thread.join()
    srv.close()
    assert res.status_code == 200
    assert hits == [], f"server made an outbound request: {hits[0][:60]!r}"


# --- date-grouped rows (Postgres returns timezone-aware datetimes) --------------------------


def _date_rows():
    from datetime import datetime, timezone

    return [
        {"date": datetime(2026, 11, 30, tzinfo=timezone.utc), "total_interactions": 12, "service_level": 81.5},
        {"date": datetime(2026, 12, 1, 9, 30, tzinfo=timezone.utc), "total_interactions": 7, "service_level": None},
    ]


def test_xlsx_export_accepts_timezone_aware_datetimes():
    from datetime import datetime

    from app.services.report_service import _export_xlsx_bytes

    chunks, content_type, _ = _export_xlsx_bytes(_date_rows(), "Daily", report_metrics=["total_interactions"])
    ws = load_workbook(io.BytesIO(b"".join(chunks))).active
    assert ws.cell(row=2, column=1).value == datetime(2026, 11, 30)
    assert ws.cell(row=3, column=1).value == datetime(2026, 12, 1, 9, 30)
    assert ws.cell(row=2, column=2).value == 12


def test_pdf_export_renders_datetimes_and_plain_values(monkeypatch):
    from datetime import datetime, timezone

    import app.services.report_service as rs

    captured = {}

    class FakeHTML:
        def __init__(self, string, **kwargs):
            captured["html"] = string

        def write_pdf(self, *args, **kwargs):
            return b"%PDF-fake"

    monkeypatch.setattr("weasyprint.HTML", FakeHTML)
    chunks, content_type, _ = rs._export_pdf_bytes(
        _date_rows(),
        "Daily",
        tenant_name="Acme",
        date_from=datetime(2026, 11, 30, tzinfo=timezone.utc),
        date_to=datetime(2026, 12, 2, tzinfo=timezone.utc),
        report_metrics=["total_interactions"],
    )
    assert content_type == "application/pdf"
    html = captured["html"]
    assert "<td>2026-11-30</td>" in html
    assert "<td>2026-12-01 09:30</td>" in html
    assert "<td>81.5</td>" in html
    assert "<td>null</td>" not in html  # missing values render as empty cells


async def test_date_grouped_report_exports_in_every_format(client, export_ctx):
    h = export_ctx["headers"]
    config = {"metrics": ["total_interactions"], "group_by": "date", "date_range": DAY}
    rid = await _create(client, h, name="Daily", config=config)
    for fmt in ("csv", "xlsx", "pdf"):
        res = await _export(client, h, rid, fmt)
        assert res.status_code == 200, (fmt, res.text)
