"""Regression tests for the spoken-correction flow and failed-step handling (fixed 2026-11-30).

Runs offline: no Gemini calls, no browser. BOLO_LIVE_MODELS must be unset.
"""

from __future__ import annotations

import asyncio
import os

import pytest
from fastapi.testclient import TestClient

from agents.firestore_schema import Collections, get_store
from agents.root_agent import resume_after_approval
from executor.models import StepResult
from gateway.main import _interpret_followup_offline, app

os.environ.pop("BOLO_LIVE_MODELS", None)

CURRENT = {"supplier": "Sharma Traders", "cartons_received": 25, "cartons_damaged": 3, "po_ref": None}


@pytest.mark.parametrize(
    "text,kind,field,value",
    [
        ("ruko, 25 nahi 28 carton", "correction", "cartons_received", 28),
        ("sorry damaged 4 the", "correction", "cartons_damaged", 4),
        ("haan theek hai", "confirm", None, None),
        ("cancel karo", "cancel", None, None),
    ],
)
def test_offline_followup_classification(text, kind, field, value):
    res = _interpret_followup_offline(text, CURRENT)
    assert res["kind"] == kind
    if field:
        assert res["changes"] == [{"field": field, "new_value": value}]


def _submit(client: TestClient) -> str:
    resp = client.post(
        "/api/tasks",
        json={
            "tenant_id": "demo-warehouse",
            "utterance_summary": "Sharma Traders ka maal aaya hai, 25 carton, 3 damaged hain",
            "supplier": "Sharma Traders",
            "cartons_received": 25,
            "cartons_damaged": 3,
            "language": "Hinglish",
            "confidence": {"supplier": 0.95},
        },
    )
    assert resp.status_code == 200
    return resp.json()["task_id"]


def test_correction_keeps_other_fields_and_updates_read_back():
    client = TestClient(app)
    task_id = _submit(client)

    fu = client.post("/api/interpret-followup", json={"text": "ruko, 25 nahi 28 carton", "current": CURRENT}).json()
    assert fu["kind"] == "correction"
    assert fu["changes"] == [{"field": "cartons_received", "new_value": 28, "old_value": 25}]

    out = client.post(
        f"/api/tasks/{task_id}/correction",
        json={"tenant_id": "demo-warehouse", "field": "cartons_received", "new_value": 28, "heard_as": fu["heard_as"]},
    ).json()
    # Damaged count must survive the correction, and the read-back must use the corrected value.
    assert out["read_back"]["cartons_received"] == 28
    assert out["read_back"]["cartons_damaged"] == 3
    assert "28 carton" in out["read_back"]["sentence"]
    task = get_store().get_doc(Collections.TASKS, task_id)
    assert task["entities"]["cartons_received"] == 28
    assert task["plan_version"] == 2


class _FailingDriver:
    """Driver stub whose first post-approval step fails."""

    def __init__(self) -> None:
        self.calls: list[str] = []

    async def execute_step(self, task_id, step, shared_outputs=None):
        self.calls.append(step.id)
        return StepResult(task_id=task_id, step_id=step.id, app=step.app, action=step.action, status="failed", error="boom")


def test_failed_step_after_approval_marks_task_failed_and_stops():
    client = TestClient(app)
    task_id = _submit(client)
    store = get_store()
    approval_id = "apr-test-failure"
    store.set_doc(
        Collections.APPROVALS,
        approval_id,
        {"id": approval_id, "tenant_id": "demo-warehouse", "task_id": task_id, "status": "pending", "payload": {}},
    )
    driver = _FailingDriver()
    res = asyncio.run(
        resume_after_approval(
            tenant_id="demo-warehouse",
            task_id=task_id,
            approval_id=approval_id,
            decision="approved",
            approver="Priya",
            store=store,
            driver=driver,  # type: ignore[arg-type]
        )
    )
    assert res["status"] == "failed"
    assert len(driver.calls) == 1, "steps after a failed step must not run"
    assert store.get_doc(Collections.TASKS, task_id)["status"] == "failed"
    events = [d["event"] for d in store.query_docs(Collections.AUDIT, {"task_id": task_id})]
    assert "task.failed" in events and "task.completed" not in events


def test_manager_pin_protects_manager_tokens_and_approvals(monkeypatch):
    monkeypatch.setenv("BOLO_MANAGER_PIN", "4321")
    client = TestClient(app)
    assert client.get("/api/auth/config").json() == {"manager_pin_required": True}
    bad = client.post("/api/auth/session", json={"subject": "x", "role": "manager", "pin": "0000"})
    assert bad.status_code == 403
    # A worker token cannot approve, and neither can an anonymous caller.
    worker = client.post("/api/auth/session", json={"subject": "ramesh", "role": "worker"}).json()["access_token"]
    for headers in ({}, {"Authorization": f"Bearer {worker}"}):
        r = client.post("/api/approvals/apr-x/decision", json={"decision": "approved"}, headers=headers)
        assert r.status_code in (401, 403)
    good = client.post("/api/auth/session", json={"subject": "priya", "role": "manager", "pin": "4321"})
    assert good.status_code == 200 and good.json()["role"] == "manager"
