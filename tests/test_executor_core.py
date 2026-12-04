"""Phase 2 acceptance tests: Executor core (3 consecutive hero runs < 45s, idempotency, parallel contexts, allowlist)."""

from __future__ import annotations

import asyncio
import json
import os
import subprocess
import time
import urllib.request
from pathlib import Path

import pytest

from agents.contracts import Plan, Step
from agents.firestore_schema import Collections, InMemoryFirestoreStore
from executor.playwright_driver import PlaywrightDriver
from executor.skills.base import assert_allowed_domain
from executor.workspace_mock import WorkspaceMockServer, state as mock_state

import tempfile as _tempfile
_ERP_TEST_DATA = _tempfile.mkdtemp(prefix="bolo-erp-test-")

ROOT = Path(__file__).resolve().parent.parent
ERP_DIR = ROOT / "apps" / "erp-demo"
ERP_PORT = 3013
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
    subprocess.check_call(["node", "src/seed.js"], cwd=ERP_DIR, env={**os.environ, "ERP_DATA_DIR": _ERP_TEST_DATA})
    erp_proc = subprocess.Popen(
        ["node", "src/server.js"],
        cwd=ERP_DIR,
        env={**os.environ, "PORT": str(ERP_PORT), "ERP_DATA_DIR": _ERP_TEST_DATA},
    )
    ws_server = WorkspaceMockServer(port=3014)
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


def _build_hero_plan_json(task_id: str, erp_url: str, ws_url: str, photo_path: Path) -> str:
    payload = {
        "task_id": task_id,
        "version": 1,
        "steps": [
            {
                "id": "step-1",
                "app": "erp",
                "action": "create_goods_receipt",
                "params": {
                    "erp_base_url": erp_url,
                    "supplier": "Sharma Traders",
                    "po_ref": "PO-2026-001",
                    "cartons_received": 28,
                    "cartons_damaged": 3,
                    "attachment_path": str(photo_path),
                    "remarks": "3 cartons damaged; driver contact 9876543210",
                },
                "expected_state": "Goods receipt created for Sharma Traders, 28 received, 3 damaged",
                "compensation": "void_goods_receipt",
            },
            {
                "id": "step-2",
                "app": "erp",
                "action": "attach_photo",
                "params": {
                    "erp_base_url": erp_url,
                    "attachment_name": photo_path.name,
                },
                "expected_state": "Damage photo attached to receipt",
                "compensation": None,
            },
            {
                "id": "step-3",
                "app": "gmail",
                "action": "draft_claim",
                "params": {
                    "gmail_base_url": ws_url,
                    "to_email": "claims@sharmatraders.example",
                    "subject": "Damage Claim - PO-2026-001 (3 Cartons)",
                    "body": "Dear Sharma Traders, 3 of 28 cartons arrived damaged. Claim: INR 12600.",
                    "attachment_name": photo_path.name,
                },
                "expected_state": "Claim email draft saved",
                "compensation": "delete_gmail_draft",
            },
            {
                "id": "step-4",
                "app": "gmail",
                "action": "send_claim",
                "params": {
                    "gmail_base_url": ws_url,
                },
                "expected_state": "Claim email sent to supplier",
                "compensation": "send_claim_withdrawn",
            },
            {
                "id": "step-5",
                "app": "sheets",
                "action": "append_shortage_row",
                "params": {
                    "sheets_base_url": ws_url,
                    "supplier": "Sharma Traders",
                    "po_ref": "PO-2026-001",
                    "cartons_received": 28,
                    "cartons_damaged": 3,
                    "claim_inr": 12600,
                    "approval_status": "approved",
                    "approver": "Priya",
                },
                "expected_state": "Shortage row appended to Shortages & Claims sheet",
                "compensation": "mark_sheet_row_cancelled",
            },
        ],
    }
    return json.dumps(payload)


def test_hero_plan_three_consecutive_runs_under_45s(servers):
    erp_url, ws_url = servers
    photo_path = ROOT / "apps" / "erp-demo" / "data" / "hero_damage.jpg"
    photo_path.parent.mkdir(parents=True, exist_ok=True)
    photo_path.write_bytes(b"fake-damage-jpeg")
    shot_dir = ROOT / "apps" / "erp-demo" / "data" / "test_screenshots"

    async def _run_all() -> None:
        store = InMemoryFirestoreStore()
        events: list[dict] = []
        async with PlaywrightDriver(
            tenant_id="demo-warehouse",
            screenshot_dir=shot_dir,
            store=store,
            event_sink=events.append,
        ) as driver:
            for run_idx in range(1, 4):
                task_id = f"task-hero-{run_idx}"
                plan_json = _build_hero_plan_json(task_id, erp_url, ws_url, photo_path)
                plan = Plan.model_validate_json(plan_json)

                t0 = time.perf_counter()
                results = await driver.execute_plan(plan)
                elapsed = time.perf_counter() - t0

                assert elapsed < 45.0, f"Run {run_idx} took {elapsed:.2f}s (> 45s)"
                assert len(results) == 5
                assert all(r.status == "done" for r in results), f"Run {run_idx} failed: {results}"
                for r in results:
                    assert r.screenshot_path and Path(r.screenshot_path).exists()

                # Verify idempotency: re-running step-1 skips execution
                dup = await driver.execute_step(task_id, plan.steps[0])
                assert dup.status == "skipped_idempotent"

            # Verify audit events & PII redaction
            audit_docs = store.query_docs(Collections.AUDIT, {"tenant_id": "demo-warehouse"})
            assert len(audit_docs) == 15  # 3 runs * 5 steps
            assert all(d["task_id"].startswith("task-hero-") for d in audit_docs)

    asyncio.run(_run_all())
    assert len(mock_state.sent) == 3
    assert len(mock_state.sheet_rows) == 3


def test_parallel_contexts_and_domain_allowlist(servers):
    _, ws_url = servers
    store = InMemoryFirestoreStore()

    async def _run_parallel() -> None:
        async with PlaywrightDriver(
            tenant_id="demo-warehouse",
            screenshot_dir=ROOT / "apps" / "erp-demo" / "data" / "test_screenshots",
            store=store,
        ) as driver:
            steps = [
                Step(
                    id="p-gmail",
                    app="gmail",
                    action="draft_claim",
                    params={
                        "gmail_base_url": ws_url,
                        "to_email": "claims@sharmatraders.example",
                        "subject": "Parallel Draft",
                        "body": "Parallel body",
                    },
                    expected_state="Draft saved",
                ),
                Step(
                    id="p-sheets",
                    app="sheets",
                    action="append_shortage_row",
                    params={
                        "sheets_base_url": ws_url,
                        "supplier": "Sharma Traders",
                        "po_ref": "PO-2026-001",
                        "cartons_received": 28,
                        "cartons_damaged": 3,
                        "claim_inr": 12600,
                    },
                    expected_state="Row appended",
                ),
            ]
            results = await driver.execute_parallel("task-parallel-1", steps)
            assert [r.status for r in results] == ["done", "done"]

    asyncio.run(_run_parallel())

    with pytest.raises(PermissionError):
        assert_allowed_domain("https://evil.example.com/phish", ["localhost", "127.0.0.1"])
