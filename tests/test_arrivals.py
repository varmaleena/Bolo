"""The real dock process: driver gate entry, supervisor count with seal check, exception routing, POD back to the driver."""
import asyncio

import pytest
from fastapi import HTTPException

from agents.sqlite_store import SQLiteDocumentStore
from gateway import arrivals, real_workflow
from gateway.identity import current_identity

TENANT = "dock-1"
DRIVER = {"uid": "drv-1", "tenant_id": TENANT, "name": "Suresh", "access_role": "employee", "job_role": "Driver"}
SUPERVISOR = {"uid": "sup-1", "tenant_id": TENANT, "name": "Ramesh", "access_role": "employee", "job_role": "Warehouse Supervisor"}
MANAGER = {"uid": "mgr-1", "tenant_id": TENANT, "name": "Priya", "access_role": "manager", "job_role": "Warehouse Supervisor"}


@pytest.fixture
def store(tmp_path, monkeypatch):
    monkeypatch.setenv("BOLO_ALLOW_DEMO_DATA", "0")
    monkeypatch.delenv("BOLO_CONNECTED_ERP_URL", raising=False)
    db = SQLiteDocumentStore(tmp_path / "dock.sqlite3")
    import agents.firestore_schema as module

    monkeypatch.setattr(module, "_DEFAULT_STORE", db)
    monkeypatch.setattr(real_workflow, "get_store", lambda: db)
    monkeypatch.setattr(arrivals, "get_store", lambda: db)
    return db


def as_user(identity):
    return current_identity.set(identity)


def driver_document(db, total="84000"):
    doc = {"analysis_id": "img-lr-1", "tenant_id": TENANT, "supplier": "Sharma Traders", "lr_no": "LR-4521",
           "vehicle_no": "TS09 UB 4521", "packages": 30, "invoice_qty": 30, "unit_price": "2800", "currency": "INR",
           "total_amount": total, "items": [{"description": "Cartons of detergent", "qty": 30, "unit": "Cartons", "unit_price": "2800"}]}
    db.set_doc("documents", doc["analysis_id"], doc)
    return doc


def gate_entry(db, **extra):
    token = as_user(DRIVER)
    try:
        return arrivals.create_arrival(DRIVER, {"vehicle_no": "ts09 ub 4521", "supplier": "Sharma Traders", "lr_no": "LR-4521",
                                                "packages": 30, "seal_no": "SL-88231", "transporter": "VRL Logistics", **extra},
                                       driver_document(db, **({"total": extra.pop("total")} if "total" in extra else {})))
    finally:
        current_identity.reset(token)


async def _noop(event):
    return None


def count(data):
    token = as_user(SUPERVISOR)
    try:
        return real_workflow.create_task({"tenant_id": TENANT, "language": "English", **data})
    finally:
        current_identity.reset(token)


def commit(db, task_id):
    token = as_user(SUPERVISOR)
    try:
        out = asyncio.run(real_workflow.confirm_task(db.get_doc("tasks", task_id), "yes", _noop))
    finally:
        current_identity.reset(token)
    if out["status"] == "awaiting_approval":
        token = as_user(MANAGER)
        try:
            out = asyncio.run(real_workflow.decide_approval(out["approval"], "approved", MANAGER, "checked", _noop))
        finally:
            current_identity.reset(token)
    return out


def test_gate_entry_asks_for_missing_facts_and_flags_the_eway_bill(store):
    missing = arrivals.create_arrival(DRIVER, {"vehicle_no": "TS09UB4521", "supplier": "Sharma Traders", "packages": 30})
    assert missing["needs_clarification"] and missing["missing_field"] == "lr_no"
    arrival = gate_entry(store)
    assert arrival["status"] == "at_dock" and arrival["vehicle_no"] == "TS09 UB 4521"
    assert "eway_bill_missing" in arrival["flags"]  # ₹84,000 consignment without an e-way bill
    assert gate_entry(store)["id"] == arrival["id"]  # the same lorry reported twice is one entry


def test_supervisor_count_asks_for_the_seal_then_routes_shortage_to_a_supplier_debit_note(store):
    arrival = gate_entry(store, eway_bill_no="EWB-1")
    asked = count({"cartons_received": 28, "cartons_damaged": 0})
    assert asked["needs_clarification"] and asked["missing_field"] == "seal_status"
    preview = count({"cartons_received": 28, "cartons_damaged": 0, "operational_details": {"seal_status": "intact"}})
    route = preview["read_back"]["arrival"]
    assert route["arrival_id"] == arrival["id"] and route["short"] == 2 and route["debit_note_qty"] == 2
    assert route["debit_note_value"] == "5600.00" and not route["transporter_claim"]
    assert "Debit note draft to the supplier for 2 short" in preview["read_back"]["sentence"] and preview["read_back"]["sentence"].rstrip().endswith("?")
    assert "Received packages differ from the LR." in preview["policy"]["reasons"]
    out = commit(store, preview["task_id"])
    assert out["status"] == "done"
    task = store.get_doc("tasks", preview["task_id"])
    note = store.get_doc("erp_debit_notes", "DN-" + preview["task_id"].removeprefix("task-").upper())
    assert note["against"] == "supplier" and note["quantity"] == 2 and note["delivery_status"] == "not_sent"
    pod = store.get_doc("pods", task["pod_id"])
    assert pod["status"] == "awaiting_driver" and pod["short"] == 2 and "seal SL-88231 intact" in pod["remarks"]
    assert store.get_doc("arrivals", arrival["id"])["status"] == "unloaded"
    assert any(n.get("event") == "pod_ready" and n["recipient_uid"] == DRIVER["uid"] for n in store.query_docs("notification_outbox"))
    assert arrivals.render_pod_pdf(pod).startswith(b"%PDF")


def test_damage_or_broken_seal_goes_to_the_transporter_and_the_driver_signs_the_pod(store):
    arrival = gate_entry(store, eway_bill_no="EWB-2")
    preview = count({"cartons_received": 30, "cartons_damaged": 2, "operational_details": {"seal_status": "toota"}})
    route = preview["read_back"]["arrival"]
    assert route["seal_status"] == "broken" and route["transporter_claim"] and route["debit_note_qty"] == 0
    assert any("seal was broken" in r for r in preview["policy"]["reasons"])
    assert commit(store, preview["task_id"])["status"] == "done"
    task = store.get_doc("tasks", preview["task_id"])
    claim = store.get_doc("erp_claims", "CL-" + preview["task_id"].removeprefix("task-").upper())
    assert claim["against"] == "transporter" and claim["transporter"] == "VRL Logistics"
    with pytest.raises(HTTPException) as other:
        arrivals.acknowledge_pod(task["pod_id"], SUPERVISOR, "accepted")
    assert other.value.status_code == 403
    signed = arrivals.acknowledge_pod(task["pod_id"], DRIVER, "accepted")
    assert signed["status"] == "accepted" and signed["detention_minutes"] >= 0
    gone = store.get_doc("arrivals", arrival["id"])
    assert gone["status"] == "gated_out" and gone["gate_out_at"]
    assert arrivals.acknowledge_pod(task["pod_id"], DRIVER, "disputed")["status"] == "accepted"  # signed once
    assert "pod.accepted" in [r["event"] for r in store.query_docs("audit", {"task_id": task["pod_id"]})]


def test_vehicle_from_another_supplier_is_not_linked_and_a_vehicle_can_be_refused(store):
    arrival = gate_entry(store, eway_bill_no="EWB-3")
    preview = count({"supplier": "Gupta Foods", "cartons_received": 10, "cartons_damaged": 0})
    assert "arrival" not in preview["read_back"]
    with pytest.raises(HTTPException):
        arrivals.reject_arrival(arrival["id"], DRIVER, "no reason")
    refused = arrivals.reject_arrival(arrival["id"], SUPERVISOR, "Seal broken and wrong supplier on LR")
    assert refused["status"] == "refused" and arrivals.open_arrivals(TENANT) == []


def test_seal_words_are_normalized():
    assert arrivals.normalize_seal("Intact") == "intact"
    assert arrivals.normalize_seal("seal tooti hai") is None or arrivals.normalize_seal("tooti") == "broken"
    assert arrivals.normalize_seal("tampered") == "broken" and arrivals.normalize_seal("no seal") == "no_seal"
    assert arrivals.normalize_seal("maybe") is None


def test_company_erp_screenshot_is_visible_to_the_team_but_not_to_other_organizations(store):
    from fastapi.testclient import TestClient
    from gateway import main
    from test_identity import account

    shot = main.SCREENSHOT_DIR / "task-shotcheck0001_erp_post.png"
    shot.parent.mkdir(parents=True, exist_ok=True)
    shot.write_bytes(b"\x89PNG\r\n\x1a\nfake")
    try:
        store.set_doc("tasks", "task-shotcheck0001", {"task_id": "task-shotcheck0001", "tenant_id": "org-a", "created_by": "owner"})
        client = TestClient(main.app)
        account(client)  # owner of org-a
        assert client.get("/api/screenshots/" + shot.name).status_code == 200
        other = TestClient(main.app)
        account(other, uid="stranger", tenant="org-b", role="owner")
        assert other.get("/api/screenshots/" + shot.name).status_code == 404
    finally:
        shot.unlink(missing_ok=True)


def test_negated_seal_is_not_reported_as_intact():
    for text in ('not intact', 'seal not intact', 'broken, not intact'):
        assert arrivals.normalize_seal(text) == 'broken'


def test_disputed_pod_does_not_gate_out_the_vehicle(store):
    gate_entry(store)
    preview = count({'cartons_received': 30, 'cartons_damaged': 0, 'operational_details': {'seal_status': 'intact'}})
    commit(store, preview['task_id'])
    task = store.get_doc('tasks', preview['task_id'])
    signed = arrivals.acknowledge_pod(task['pod_id'], DRIVER, 'disputed', 'Count needs review')
    row = store.get_doc('arrivals', signed['arrival_id'])
    assert row['status'] == 'disputed'
    assert not row.get('gate_out_at')


def test_manager_cannot_open_another_teams_pod(store):
    store.set_doc('pods','private-pod',{'id':'private-pod','tenant_id':TENANT,'driver_uid':'other-driver','supervisor_uid':'other-supervisor'})
    store.set_doc('memberships',f'{TENANT}:other-supervisor',{'uid':'other-supervisor','tenant_id':TENANT,'manager_uid':'different-manager'})
    with pytest.raises(HTTPException) as error:
        arrivals._pod_for('private-pod',MANAGER)
    assert error.value.status_code == 403
    store.set_doc('memberships',f'{TENANT}:other-supervisor',{'uid':'other-supervisor','tenant_id':TENANT,'manager_uid':MANAGER['uid']})
    assert arrivals._pod_for('private-pod',MANAGER)['id'] == 'private-pod'


def test_seal_negations_and_hinglish_are_read_both_ways():
    cases = {
        'seal is not broken': 'intact', 'no tampering': 'intact', 'untampered': 'intact', 'intact, not broken': 'intact',
        "seal isn't broken": 'intact', 'seal theek hai': 'intact', 'seal tooti nahi hai': 'intact',
        'seal toota hai': 'broken', 'theek nahi hai': 'broken', 'seal was cut': 'broken',
        'was intact but now broken': 'broken',  # contradictory: a person checks it
    }
    for text, expected in cases.items():
        assert arrivals.normalize_seal(text) == expected, text
