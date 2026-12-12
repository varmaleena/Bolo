"""Phase 3 acceptance tests: Verifier cross-checks, ?ui=v2 computer-use fallback, and skill learning."""

from __future__ import annotations

import asyncio
import os
import subprocess
import time
import urllib.request
from pathlib import Path

import pytest

from agents.contracts import Plan, Step
from agents.firestore_schema import Collections, InMemoryFirestoreStore
from agents.verifier import Verifier
from executor.computer_use_loop import build_computer_use_tool, learned_skill_key
from executor.playwright_driver import PlaywrightDriver
from executor.workspace_mock import WorkspaceMockServer

import tempfile as _tempfile
_ERP_TEST_DATA = _tempfile.mkdtemp(prefix="bolo-erp-test-")

ROOT = Path(__file__).resolve().parent.parent
ERP_DIR = ROOT / "apps" / "erp-demo"
ERP_PORT = 3015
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
    ws_server = WorkspaceMockServer(port=3016)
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


def test_google_genai_computer_use_tool_contract():
    tool = build_computer_use_tool()
    assert tool.computer_use is not None
    assert str(tool.computer_use.environment).endswith("ENVIRONMENT_BROWSER")
    assert tool.computer_use.enable_prompt_injection_detection is True


def test_ui_v2_triggers_computer_use_fallback_verifier_and_skill_learning(servers):
    erp_url, ws_url = servers
    photo_path = ROOT / "apps" / "erp-demo" / "data" / "v2_damage.jpg"
    photo_path.parent.mkdir(parents=True, exist_ok=True)
    photo_path.write_bytes(b"fake-damage-jpeg")
    shot_dir = ROOT / "apps" / "erp-demo" / "data" / "test_screenshots_p3"

    store = InMemoryFirestoreStore()
    events: list[dict] = []

    plan = Plan(
        task_id="task-ui-v2-adapt",
        version=1,
        steps=[
            Step(
                id="step-1",
                app="erp",
                action="create_goods_receipt",
                params={
                    "erp_base_url": erp_url,
                    "ui_version": "v2",
                    "supplier": "Sharma Traders",
                    "po_ref": "PO-2026-001",
                    "cartons_received": 28,
                    "cartons_damaged": 3,
                    "attachment_path": str(photo_path),
                    "remarks": "UI v2 self-healing test",
                },
                expected_state="Goods receipt shows Supplier Sharma Traders, Received 28, Damaged 3",
                compensation="void_goods_receipt",
            ),
            Step(
                id="step-2",
                app="gmail",
                action="draft_claim",
                params={
                    "gmail_base_url": ws_url,
                    "to_email": "claims@sharmatraders.example",
                    "subject": "Damage Claim v2",
                    "body": "3 damaged cartons",
                    "attachment_name": photo_path.name,
                },
                expected_state="Draft saved",
            ),
            Step(
                id="step-3",
                app="gmail",
                action="send_claim",
                params={"gmail_base_url": ws_url},
                expected_state="Sent email verified",
            ),
            Step(
                id="step-4",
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
                expected_state="Row appended to Sheets",
            ),
        ],
    )

    async def _run() -> None:
        async with PlaywrightDriver(
            tenant_id="demo-warehouse",
            screenshot_dir=shot_dir,
            store=store,
            event_sink=events.append,
        ) as driver:
            results = await driver.execute_plan(plan)
            assert len(results) == 4
            assert all(r.status == "done" for r in results), f"Failed: {results}"
            assert all(r.verifier_verdict == "pass" for r in results)

            # Step 1 must have fallen back to computer_use and learned the v2 skill
            assert results[0].path == "computer_use"
            assert results[0].learned_skill_id == learned_skill_key("demo-warehouse",plan.steps[0],"v2")
            assert results[0].output["gr_number"].startswith("GR-")

            # Subsequent steps still used fast-path skills
            assert results[1].path == "skill"
            assert results[2].path == "skill"
            assert results[3].path == "skill"

            # Verify mismatch triggers 'undo' verdict in Verifier
            bad_step = plan.steps[0].model_copy(
                update={
                    "params": {**plan.steps[0].params, "cartons_received": 999},
                }
            )
            erp_page = driver.get_page("erp")
            bad_verdict = await Verifier().verify_step(erp_page, bad_step, results[0].output)
            assert bad_verdict.verdict == "undo"
            assert bad_verdict.cross_check_passed is False

            # A second task on the changed UI replays the learned skill with new values (no computer use).
            replay_plan = Plan(
                task_id="task-ui-v2-replay",
                version=1,
                steps=[
                    plan.steps[0].model_copy(
                        update={"params": {**plan.steps[0].params, "cartons_received": 31, "cartons_damaged": 2}}
                    )
                ],
            )
            replay = await driver.execute_plan(replay_plan)
            assert replay[0].status == "done", replay
            assert replay[0].path == "learned_skill"
            assert replay[0].output["gr_number"].startswith("GR-")

    asyncio.run(_run())

    # Learned skill persisted in Firestore store
    learned_skill = store.get_doc(Collections.SKILLS, learned_skill_key("demo-warehouse",plan.steps[0],"v2"))
    assert learned_skill is not None
    assert learned_skill["ui_version"] == "v2"
    # Learned skill is a replayable action list; offline runs are labelled as such, never as Gemini.
    script = learned_skill["selector_script"]
    # Task values are stored as parameter names so the skill replays with the next task's numbers.
    assert any(a["selector"] == "#qty_received" and a["param"] == "cartons_received" for a in script)
    assert learned_skill["engine"] in {"offline-dom-planner"} or learned_skill["engine"].startswith("gemini:")

    # Toast & fallback audit events emitted
    assert any(e.get("type") == "toast" and "v2" in e.get("message", "") for e in events)
    audit_events = [d["event"] for d in store.query_docs(Collections.AUDIT, {"task_id": "task-ui-v2-adapt"})]
    assert "step.erp.create_goods_receipt.skill_fallback" in audit_events
    assert "skill.learned" in audit_events
