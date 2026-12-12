"""Posting confirmed receipts into the organization's existing web ERP through its UI (real browser, demo ERP).

Runs offline: the computer-use fallback uses the offline planner when BOLO_LIVE_MODELS is unset.
"""
import asyncio
import os
import subprocess
import tempfile
import time
import urllib.request
from pathlib import Path

import pytest

from agents.sqlite_store import SQLiteDocumentStore
from gateway import erp_connector, real_workflow

ROOT = Path(__file__).resolve().parents[1]
ERP_DIR = ROOT / "apps" / "erp-demo"
ERP_PORT = 3021
ERP_URL = f"http://127.0.0.1:{ERP_PORT}"


def _erp_receipt_count() -> int:
    with urllib.request.urlopen(f"{ERP_URL}/internal/receipts-count", timeout=3) as resp:  # pragma: no cover - optional
        return int(resp.read())


@pytest.fixture(scope="module")
def erp_server():
    data_dir = tempfile.mkdtemp(prefix="bolo-erp-connector-")
    env = {**os.environ, "PORT": str(ERP_PORT), "ERP_DATA_DIR": data_dir, "BOLO_INTERNAL_ERP_KEY":"isolated-test-service-key"}
    subprocess.check_call(["node", "src/seed.js"], cwd=ERP_DIR, env=env)
    proc = subprocess.Popen(["node", "src/server.js"], cwd=ERP_DIR, env=env)
    deadline = time.time() + 15
    while time.time() < deadline:
        try:
            urllib.request.urlopen(f"{ERP_URL}/healthz", timeout=1)
            break
        except Exception:
            time.sleep(0.2)
    yield ERP_URL
    proc.terminate()
    proc.wait(timeout=5)


@pytest.fixture
def real_store(tmp_path, monkeypatch, erp_server):
    monkeypatch.setenv("BOLO_ALLOW_DEMO_DATA", "0")
    monkeypatch.delenv("BOLO_LIVE_MODELS", raising=False)
    monkeypatch.setenv("BOLO_CONNECTED_ERP_URL", erp_server)
    store = SQLiteDocumentStore(tmp_path / "erp.sqlite3")
    import agents.firestore_schema as module

    monkeypatch.setattr(module, "_DEFAULT_STORE", store)
    monkeypatch.setattr(real_workflow, "get_store", lambda: store)
    monkeypatch.setattr(erp_connector, "get_store", lambda: store)
    return store


def _confirmed_task(store, received: int, damaged: int = 0) -> str:
    data = {"tenant_id": "owner", "supplier": "Sharma Traders", "po_ref": "PO-2026-001", "cartons_received": received,
            "cartons_damaged": damaged, "unit_price": 4200, "currency": "INR", "language": "English"}
    preview = real_workflow.create_task(data,{"supplier":"Sharma Traders","invoice_qty":received,"unit_price":"4200","currency":"INR","po_ref":"PO-2026-001"})
    task = store.get_doc("tasks", preview["task_id"])
    events: list[dict] = []

    async def emit(event):
        events.append(event)

    async def run():
        out = await real_workflow.confirm_task(task, "yes", emit)
        assert out["status"] == "done", out
        return await erp_connector.post_to_erp(task["task_id"], emit)

    state = asyncio.run(run())
    return preview["task_id"], state, events


def test_confirmed_receipt_is_posted_into_the_company_erp_once(real_store):
    task_id, state, events = _confirmed_task(real_store, 25)
    assert state["status"] == "posted" and state["external_gr"].startswith("GR-")
    assert state["path"] == "skill"
    task = real_store.get_doc("tasks", task_id)
    assert task["gr_number"].startswith("GR-") and task["erp_post"]["external_gr"] == state["external_gr"]
    assert any(e.get("type") == "erp_post" and e.get("status") == "posted" for e in events)
    # Calling again never creates a second ERP receipt.
    again = asyncio.run(erp_connector.post_to_erp(task_id, lambda e: asyncio.sleep(0)))
    assert again["external_gr"] == state["external_gr"]
    audit = [r["event"] for r in real_store.query_docs("audit", {"task_id": task_id})]
    assert "erp_post.posted" in audit
    asyncio.run(erp_connector.close_drivers())


def test_changed_erp_screen_recovers_then_replays_the_learned_skill(real_store, monkeypatch):
    monkeypatch.setenv("BOLO_CONNECTED_ERP_UI", "v2")
    _, first, _ = _confirmed_task(real_store, 28, 0)
    assert first["status"] == "posted" and first["path"] == "computer_use" and first["learned_skill_id"]
    _, second, _ = _confirmed_task(real_store, 30, 0)
    assert second["status"] == "posted" and second["path"] == "learned_skill"
    assert second["external_gr"] != first["external_gr"]
    asyncio.run(erp_connector.close_drivers())


def test_not_configured_means_no_external_posting(real_store, monkeypatch):
    monkeypatch.delenv("BOLO_CONNECTED_ERP_URL")
    _, state, _ = _confirmed_task(real_store, 12)
    assert state is None


def test_two_approvals_at_once_are_entered_one_after_the_other(real_store):
    task_ids = []
    for received in (21, 22):
        preview = real_workflow.create_task({"tenant_id": "owner", "supplier": "Sharma Traders", "po_ref": "PO-2026-001",
                                             "cartons_received": received, "cartons_damaged": 0, "unit_price": 4200,
                                             "currency": "INR", "language": "English"})
        task = real_store.get_doc("tasks", preview["task_id"])
        assert asyncio.run(real_workflow.confirm_task(task, "yes", lambda e: asyncio.sleep(0)))["status"] == "done"
        task_ids.append(preview["task_id"])
    events: list[dict] = []

    async def emit(event):
        events.append(event)

    async def both():
        out = await asyncio.gather(*(erp_connector.post_to_erp(t, emit) for t in task_ids))
        await erp_connector.close_drivers()
        return out

    first, second = asyncio.run(both())
    assert first["status"] == second["status"] == "posted"
    assert first["external_gr"] != second["external_gr"]
    assert any(e.get("type") == "erp_post" and e.get("status") == "queued" for e in events)


def test_learned_skill_key_presses_reach_the_field_that_was_clicked(real_store, monkeypatch):
    """Regression: a recorded Backspace after clicking 'Damaged' once erased a digit of the received quantity."""
    from agents.firestore_schema import Collections

    monkeypatch.setenv("BOLO_CONNECTED_ERP_UI", "v2")
    from executor.computer_use_loop import learned_skill_key
    from agents.contracts import Step
    key=learned_skill_key('owner',Step(id='fixture',app='erp',action='create_goods_receipt',params={'erp_base_url':ERP_URL},expected_state='Fixture receipt'), 'v2')
    real_store.set_doc(Collections.SKILLS, key, {
        "id": key, "tenant_id":"owner", "status":"verified", "app": "erp", "action": "create_goods_receipt", "ui_version": "v2",
        "engine": "gemini:test", "selector_script": [
            {"op": "click", "selector": "#qty_received", "value": None, "param": None},
            {"op": "type", "selector": None, "value": None, "param": "cartons_received"},
            {"op": "click", "selector": "#cartons_damaged", "value": None, "param": None},
            {"op": "press_key", "selector": None, "value": "Backspace", "param": None},
            {"op": "type", "selector": None, "value": None, "param": "cartons_damaged"},
            {"op": "click", "selector": "#remarks", "value": None, "param": None},
            {"op": "type", "selector": None, "value": None, "param": "remarks"},
            {"op": "click", "selector": "#submit-receipt-v2", "value": None, "param": None},
        ]})
    _, state, _ = _confirmed_task(real_store, 23, 0)
    asyncio.run(erp_connector.close_drivers())
    assert state["path"] == "learned_skill" and state["status"] == "posted", state
    with urllib.request.urlopen(f"{ERP_URL}/internal/receipts/{state['external_gr']}", timeout=3) as resp:
        import json

        row = json.loads(resp.read())
    assert row["cartons_received"] == 23 and row["cartons_damaged"] == 0


def test_company_erp_is_visible_read_only_through_bolo(real_store):
    from fastapi.testclient import TestClient
    from gateway import main
    from test_identity import account

    anonymous = TestClient(main.app)
    assert anonymous.get("/api/erp-view/goods-receipt").status_code == 401
    client = TestClient(main.app)
    account(client)
    page = client.get("/api/erp-view/goods-receipt")
    assert page.status_code == 200 and "LegacyERP" in page.text and "Read-only view of the company ERP" in page.text
    assert 'href="/api/erp-view/purchasing' in page.text and 'href="/purchasing' not in page.text
    assert "<button disabled" in page.text
    assert client.post("/api/erp-view/goods-receipt", data={"supplier": "x"}).status_code == 405


def test_internal_erp_starts_empty_and_isolates_each_organization(real_store,monkeypatch,erp_server):
    import httpx
    monkeypatch.setenv('BOLO_INTERNAL_ERP','1')
    monkeypatch.setenv('BOLO_INTERNAL_ERP_URL',erp_server)
    monkeypatch.setenv('BOLO_INTERNAL_ERP_KEY','isolated-test-service-key')
    def read_receipts(tenant):
        with httpx.Client(base_url=erp_server+'/tenant/'+tenant,follow_redirects=True) as client:
            client.post('/login',data={'username':'supervisor','password':'bolo-erp-demo'})
            return client.get('/goods-receipt').text
    assert 'Sharma Traders' not in read_receipts('owner')
    task_id,state,events=_confirmed_task(real_store,28)
    assert state['status']=='posted',state
    assert 'Sharma Traders' in read_receipts('owner')
    other=read_receipts('other-organization')
    assert 'Sharma Traders' not in other and state['external_gr'] not in other
    headers={'X-Bolo-Internal-Key':'isolated-test-service-key'}
    with httpx.Client(base_url=erp_server+'/tenant/owner') as client:
        original={'gr_number':state['external_gr'],'accepted':25,'held':3,'rejected':0,'revision':7}
        assert client.post('/internal/disposition',headers=headers,json=original).status_code==200
        assert client.post('/internal/disposition',headers=headers,json={**original,'accepted':24,'held':4,'revision':8}).status_code==200
        assert client.post('/internal/disposition',headers=headers,json=original).status_code==409
        actual=client.get('/internal/receipts/'+state['external_gr']).json()
        assert actual['accepted_qty']==24 and actual['held_qty']==4
    real_workflow.undo_task(real_store.get_doc('tasks',task_id))
    async def emit(event): pass
    reversed_state=asyncio.run(erp_connector.void_internal_post(task_id,emit))
    assert reversed_state['status']=='voided'
    assert asyncio.run(erp_connector.void_internal_post(task_id,emit))['status']=='voided'
