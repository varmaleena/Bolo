"""Phase 4 acceptance tests: ADK agents, Policy rules, ApprovalGate, corrections, Insights, and controls."""

from __future__ import annotations

import asyncio
import os
import subprocess
import time
import urllib.request
from pathlib import Path

import pytest

from agents.callbacks import authorize_tool_call, before_model_redact
from agents.contracts import TaskEntities
from agents.firestore_schema import Collections, InMemoryFirestoreStore
from agents.insights import build_insights_agent, supplier_scorecard
from agents.policy import evaluate_policy
from agents.root_agent import (
    apply_text_correction,
    resume_after_approval,
    root_agent,
    run_text_task,
)
from executor.playwright_driver import PlaywrightDriver
from executor.workspace_mock import WorkspaceMockServer
from mcp.audit_server import query_audit

ROOT = Path(__file__).resolve().parent.parent
ERP_DIR = ROOT / "apps" / "erp-demo"
ERP_PORT = 3017
ERP_URL = f"http://127.0.0.1:{ERP_PORT}"


def _wait_for_health(url: str, timeout_s: float = 15.0) -> None:
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=1.5) as resp:
                if resp.status == 200:
                    return
        except Exception:
            pass
        time.sleep(0.2)
    raise RuntimeError(f"Service did not become healthy: {url}")


@pytest.fixture(scope="module")
def servers():
    subprocess.check_call(["node", "src/seed.js"], cwd=ERP_DIR)
    erp_proc = subprocess.Popen(
        ["node", "src/server.js"],
        cwd=ERP_DIR,
        env={**os.environ, "PORT": str(ERP_PORT)},
    )
    ws_server = WorkspaceMockServer(port=3018)
    ws_server.start()
    try:
        _wait_for_health(f"{ERP_URL}/healthz")
        _wait_for_health(f"{ws_server.base_url}/healthz")
        yield ERP_URL, ws_server.base_url
    finally:
        ws_server.stop()
        erp_proc.terminate()
        try:
            erp_proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            erp_proc.kill()


def test_adk_agent_graph_construction():
    assert root_agent.name == "bolo_orchestrator"
    assert [a.name for a in root_agent.sub_agents] == ["Planner", "Policy", "ApprovalGate", "Executor"]
    insights = build_insights_agent()
    assert insights.name == "Insights"


def test_text_task_approval_resume_and_insights(servers):
    erp_url, ws_url = servers
    photo_path = ROOT / "apps" / "erp-demo" / "data" / "p4_damage.jpg"
    photo_path.parent.mkdir(parents=True, exist_ok=True)
    photo_path.write_bytes(b"fake-damage-jpeg")
    shot_dir = ROOT / "apps" / "erp-demo" / "data" / "test_screenshots_p4"

    store = InMemoryFirestoreStore()
    entities = TaskEntities(
        supplier="Sharma Traders",
        supplier_id="sup-001",
        cartons_received=25,
        cartons_damaged=3,
        po_ref="PO-2026-001",
        language="hi-Latn",
        confidence={"supplier": 0.94, "cartons_received": 0.96, "cartons_damaged": 0.95},
    )

    async def _run() -> None:
        async with PlaywrightDriver(
            tenant_id="demo-warehouse",
            screenshot_dir=shot_dir,
            store=store,
        ) as driver:
            # 1. Start task -> pauses at ApprovalGate (> 10,000 INR)
            res = await run_text_task(
                tenant_id="demo-warehouse",
                entities=entities,
                erp_base_url=erp_url,
                workspace_base_url=ws_url,
                attachment_path=str(photo_path),
                task_id="task-p4-hero",
                store=store,
                driver=driver,
            )
            assert res["status"] == "awaiting_approval"
            assert res["policy"].verdict == "needs_approval"
            assert any("SOP-7" in r for r in res["policy"].reasons)
            assert res["plan"].version == 1
            assert len(res["results"]) == 3  # erp.create, erp.attach, gmail.draft

            # 2. Apply text correction (25 -> 28 cartons) -> Plan.version increments to 2
            corr = apply_text_correction(
                tenant_id="demo-warehouse",
                task_id="task-p4-hero",
                field="cartons_received",
                new_value=28,
                heard_as="ruko, 25 nahi, 28 carton",
                store=store,
            )
            assert corr["plan"].version == 2
            assert corr["entities"].cartons_received == 28

            # 3. Manager approves -> resumes and finishes Gmail send + Sheets append
            done = await resume_after_approval(
                tenant_id="demo-warehouse",
                task_id="task-p4-hero",
                approval_id=res["approval"]["id"],
                decision="approved",
                approver="Priya",
                reason="Verified damage photo",
                store=store,
                driver=driver,
            )
            assert done["status"] == "done"
            assert len(done["results"]) == 2
            assert all(r.status == "done" and r.verifier_verdict == "pass" for r in done["results"])

    asyncio.run(_run())

    # Audit trail contains submitted, policy, correction, approval.requested, approval.approved, completed
    audit_events = [d["event"] for d in store.query_docs(Collections.AUDIT, {"task_id": "task-p4-hero"})]
    for expected_evt in (
        "task.submitted",
        "policy.evaluated",
        "task.correction",
        "approval.requested",
        "approval.approved",
        "task.completed",
    ):
        assert expected_evt in audit_events

    # Cost recorded on task
    task_doc = store.get_doc(Collections.TASKS, "task-p4-hero")
    assert task_doc is not None and task_doc["cost"]["input_tokens"] > 0

    # Insights queries
    high_claims = query_audit(tenant_id="demo-warehouse", task_id="task-p4-hero", min_claim_inr=10000, store=store)
    assert len(high_claims) == 1
    scorecard = supplier_scorecard(tenant_id="demo-warehouse", task_id="task-p4-hero", store=store)
    assert scorecard[0]["supplier"] == "Sharma Traders"
    assert scorecard[0]["damaged"] == 3


def test_policy_rules_and_cross_cutting_controls():
    store = InMemoryFirestoreStore()

    # Low confidence -> block
    low_conf = TaskEntities(
        supplier="Sharma",
        cartons_received=28,
        cartons_damaged=3,
        po_ref="PO-2026-001",
        language="hi-Latn",
        confidence={"supplier": 0.65},
    )
    d1 = evaluate_policy(tenant_id="demo-warehouse", task_id="t-low", entities=low_conf, store=store)
    assert d1.verdict == "block"

    # Over-receipt (> 30 * 1.1 = 33) -> block
    over = TaskEntities(
        supplier="Sharma Traders",
        cartons_received=40,
        cartons_damaged=0,
        po_ref="PO-2026-001",
        language="en-IN",
        confidence={"supplier": 0.95},
    )
    d2 = evaluate_policy(tenant_id="demo-warehouse", task_id="t-over", entities=over, store=store)
    assert d2.verdict == "block"
    assert any("SOP-2" in r for r in d2.reasons)

    # Quantity mismatch vs challan -> needs_approval
    mismatch = TaskEntities(
        supplier="Sharma Traders",
        cartons_received=28,
        cartons_damaged=1,
        po_ref="PO-2026-001",
        language="hi-Latn",
        confidence={"supplier": 0.95},
    )
    d3 = evaluate_policy(
        tenant_id="demo-warehouse",
        task_id="t-mis",
        entities=mismatch,
        challan_qty=25,
        store=store,
    )
    assert d3.verdict == "needs_approval"
    assert any("quantity_mismatch" in r for r in d3.reasons)

    # Denied tool call is audited
    with pytest.raises(PermissionError):
        authorize_tool_call(
            agent_name="Verifier",
            tool_name="run_skill",
            tenant_id="demo-warehouse",
            task_id="t-authz",
            store=store,
        )
    denied = store.query_docs(Collections.AUDIT, {"task_id": "t-authz"})
    assert len(denied) == 1 and denied[0]["event"] == "tool.denied"

    # PII redaction
    assert before_model_redact("Call driver at +91 9876543210") == "Call driver at [REDACTED_PHONE]"
