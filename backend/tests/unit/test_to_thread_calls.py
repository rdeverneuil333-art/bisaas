"""Regression tests: anyio.to_thread.run_sync does not forward keyword arguments.

Every call must wrap the target in functools.partial (or a lambda) instead of
passing kwargs to run_sync, otherwise anyio raises TypeError at runtime.
"""
from __future__ import annotations

import ast
import uuid
from pathlib import Path
from typing import Any, Dict, List

import pytest

from connectors import amazon_connect
from connectors.amazon_connect import AmazonConnectConnector

BACKEND_ROOT = Path(__file__).resolve().parents[2]
SOURCE_DIRS = ("app", "connectors")


def _is_run_sync_call(node: ast.Call) -> bool:
    func = node.func
    return isinstance(func, ast.Attribute) and func.attr == "run_sync" and (
        (isinstance(func.value, ast.Attribute) and func.value.attr == "to_thread")
        or (isinstance(func.value, ast.Name) and func.value.id == "to_thread")
    )


def test_no_run_sync_call_passes_keyword_arguments():
    offenders: List[str] = []
    for src_dir in SOURCE_DIRS:
        for path in (BACKEND_ROOT / src_dir).rglob("*.py"):
            tree = ast.parse(path.read_text(), filename=str(path))
            for node in ast.walk(tree):
                if not isinstance(node, ast.Call) or not _is_run_sync_call(node):
                    continue
                # anyio only accepts these keywords on run_sync itself.
                bad = [kw.arg or "**" for kw in node.keywords if kw.arg not in {"abandon_on_cancel", "cancellable", "limiter"}]
                if bad:
                    offenders.append(f"{path.relative_to(BACKEND_ROOT)}:{node.lineno} -> {bad}")
    assert not offenders, "run_sync called with keyword arguments:\n" + "\n".join(offenders)


class _FakeConnectClient:
    def __init__(self) -> None:
        self.calls: List[Dict[str, Any]] = []

    def list_users(self, **kwargs: Any) -> Dict[str, Any]:
        self.calls.append({"op": "list_users", **kwargs})
        if "NextToken" not in kwargs:
            return {"UserSummaryList": [{"Id": "u1"}], "NextToken": "t2"}
        return {"UserSummaryList": [{"Id": "u2"}]}

    def list_queues(self, **kwargs: Any) -> Dict[str, Any]:
        self.calls.append({"op": "list_queues", **kwargs})
        return {"QueueSummaryList": [{"Id": "q1"}]}


@pytest.fixture
def fake_connect(monkeypatch):
    client = _FakeConnectClient()
    monkeypatch.setattr(amazon_connect.boto3, "client", lambda *a, **k: client)
    return client


def _connector() -> AmazonConnectConnector:
    return AmazonConnectConnector(
        connector_id=uuid.uuid4(),
        tenant_id=uuid.uuid4(),
        credentials={"access_key_id": "a", "secret_access_key": "s", "instance_id": "inst-1"},
        settings={},
    )


@pytest.mark.anyio
async def test_amazon_connect_iterates_users_through_thread(fake_connect):
    users = [u async for u in _connector()._iterate_agents_raw()]
    assert [u["Id"] for u in users] == ["u1", "u2"]
    assert fake_connect.calls[0] == {"op": "list_users", "InstanceId": "inst-1", "MaxResults": 50}
    assert fake_connect.calls[1]["NextToken"] == "t2"


@pytest.mark.anyio
async def test_amazon_connect_iterates_queues_through_thread(fake_connect):
    queues = [q async for q in _connector()._iterate_queues_raw()]
    assert [q["Id"] for q in queues] == ["q1"]
    assert fake_connect.calls == [{"op": "list_queues", "InstanceId": "inst-1", "MaxResults": 50}]
