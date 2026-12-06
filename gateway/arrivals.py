"""Vehicle arrivals at the dock, following the real receiving process.

1. Gate entry: the driver reports vehicle, supplier, LR (bilty) number, package count and seal number, with the
   invoice/challan photo. The e-way bill is flagged when the consignment value needs one.
2. Count: the supervisor counts against the LR and the document and states the seal condition. Their goods receipt
   links to the arrival (see real_workflow.create_task).
3. Routing: a shortage with the seal intact was short-shipped, so it is a debit-note draft to the supplier; damage or a
   broken seal happened in transit, so it is a claim draft to the transporter.
4. Proof of delivery: once the receipt is committed, a POD with the supervisor's remarks goes back to the driver, who
   accepts or disputes it (the co-signature). Accepting records gate-out and detention time.

Nothing is sent to suppliers or transporters from here: debit notes and claims are drafts.
"""

from __future__ import annotations

import io
import re
import time
import uuid
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import Response

from agents.firestore_schema import get_store
from agents.transactions import check, put

router = APIRouter()

OPEN = "at_dock"
SEAL_CONDITIONS = {"intact", "broken", "no_seal"}
_VEHICLE = re.compile(r"^[A-Z0-9][A-Z0-9 \-]{3,18}[A-Z0-9]$")


def now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _identity(request: Request | None = None) -> dict[str, Any]:
    from gateway.identity import current_identity

    member = current_identity.get() or (getattr(request.state, "identity", None) if request else None)
    if not member:
        raise HTTPException(401, "Sign in required")
    return member


def _audit(tenant: str, ref: str, event: str, actor: str | None, details: dict[str, Any]):
    identifier = "aud-" + uuid.uuid4().hex
    return put("audit", identifier, {"id": identifier, "tenant_id": tenant, "task_id": ref, "actor": actor or "system",
                                     "event": event, "after": details, "before": None, "ts": now(), "trace_id": ref})


def eway_threshold() -> Decimal:
    from agents.model_config import load_policies_config

    return Decimal(str(load_policies_config().get("eway_bill_threshold_inr", 50000)))


_SEAL_BROKEN = {"broken", "break", "tampered", "tamper", "tampering", "cut", "damaged", "toota", "tuta", "tooti", "tuti", "toot", "phata", "khula"}
_SEAL_INTACT = {"intact", "ok", "okay", "theek", "thik", "sahi", "sealed", "good", "fine", "proper", "sound"}
_NEGATE_BEFORE = {"not", "no", "never", "without", "isnt", "wasnt", "na"}
_NEGATE_AFTER = {"nahi", "nahin", "nai", "na"}
_NO_SEAL = {"no seal", "none", "unsealed", "no", "without seal", "seal missing", "missing seal", "no seal on it"}


def normalize_seal(value: Any) -> str | None:
    """Map what the agent or form sends to intact / broken / no_seal; anything else is not a seal condition.

    Negation counts both ways: "not broken", "no tampering", "untampered" and "tooti nahi" mean intact; "not intact"
    and "theek nahi" mean broken. If a sentence says the seal is both fine and broken, it is treated as broken so a
    person looks at it.
    """
    text = re.sub(r"[^a-z\s]", " ", str(value or "").casefold().replace("'", "")).strip()
    text = re.sub(r"\s+", " ", text)
    if not text:
        return None
    if text in _NO_SEAL:
        return "no_seal"
    words = text.split()

    def negated(i: int) -> bool:
        return any(w in _NEGATE_BEFORE for w in words[max(0, i - 2):i]) or any(w in _NEGATE_AFTER for w in words[i + 1:i + 3])

    broken = intact = False
    for i, word in enumerate(words):
        if word.startswith("un") and (word[2:] in _SEAL_BROKEN):  # untampered, unbroken
            intact = True
        elif word in _SEAL_BROKEN:
            if negated(i):
                intact = True
            else:
                broken = True
        elif word in _SEAL_INTACT:
            if negated(i):
                broken = True
            else:
                intact = True
    if broken:
        return "broken"
    if intact:
        return "intact"
    return None


# --- Gate entry ------------------------------------------------------------------------------------------------


def create_arrival(identity: dict[str, Any], data: dict[str, Any], document: dict[str, Any] | None = None) -> dict[str, Any]:
    """Record a vehicle at the gate. Returns {'needs_clarification':...} when a required fact is missing."""
    store = get_store()
    tenant = identity["tenant_id"]
    document = document or {}
    vehicle = re.sub(r"\s+", " ", str(data.get("vehicle_no") or document.get("vehicle_no") or "")).strip().upper()
    supplier = str(data.get("supplier") or document.get("supplier") or "").strip()
    lr_no = str(data.get("lr_no") or document.get("lr_no") or "").strip()
    packages = data.get("packages") if data.get("packages") is not None else document.get("packages")
    for field, value, question in (
        ("vehicle_no", vehicle, "What is the vehicle number?"),
        ("supplier", supplier, "Which supplier is this load from?"),
        ("lr_no", lr_no, "What is the LR or bilty number?"),
    ):
        if not value:
            return {"needs_clarification": True, "missing_field": field, "question": question}
    if not _VEHICLE.match(vehicle):
        return {"needs_clarification": True, "missing_field": "vehicle_no", "question": "Please say the vehicle number again, letter by letter."}
    if packages is None:
        return {"needs_clarification": True, "missing_field": "packages", "question": "How many packages are written on the LR?"}
    if isinstance(packages, bool) or not isinstance(packages, (int, float)) or int(packages) != packages or not 0 < packages <= 100000:
        return {"needs_clarification": True, "missing_field": "packages", "question": "How many packages are written on the LR?"}
    packages = int(packages)
    if len(supplier) > 200 or len(lr_no) > 60:
        raise HTTPException(422, "Supplier or LR number is too long")
    for row in store.query_docs("arrivals", {"tenant_id": tenant}):
        if row.get("status") in {OPEN,'unloaded','disputed'} and row.get("vehicle_no") == vehicle and row.get("lr_no") == lr_no:
            if row.get('driver_uid') and row['driver_uid']!=identity.get('uid'):
                raise HTTPException(409,'This vehicle and LR were already reported by another driver. Ask the supervisor to verify the entry.')
            return row  # retrying or reconnecting must not create another entry
    seal_no = str(data.get("seal_no") or document.get("seal_no") or "").strip() or None
    eway = str(data.get("eway_bill_no") or document.get("eway_bill_no") or "").strip() or None
    from gateway.real_workflow import amount

    value = amount(document.get("total_amount"))
    flags = []
    if value is not None and value >= eway_threshold() and not eway:
        flags.append("eway_bill_missing")
    if document.get("packages") is not None and document.get("packages") != packages:
        flags.append("packages_differ_from_document")
    if document.get("vehicle_no") and re.sub(r"\W", "", str(document["vehicle_no"]).upper()) != re.sub(r"\W", "", vehicle):
        flags.append("vehicle_differs_from_document")
    identifier = "ARR-" + uuid.uuid4().hex[:10].upper()
    arrival = {
        "id": identifier, "tenant_id": tenant, "status": OPEN, "vehicle_no": vehicle, "supplier": supplier,
        "lr_no": lr_no, "packages": packages, "seal_no": seal_no, "eway_bill_no": eway,
        "transporter": str(data.get("transporter") or document.get("transporter") or "").strip() or None,
        "document_id": document.get("analysis_id"), "flags": flags, "arrived_at": now(), "arrived_ts": time.time(),
        "driver_uid": identity.get("uid"), "driver_name": identity.get("name"), "created_by": identity.get("uid"),
    }
    store.atomic_commit([put("arrivals", identifier, arrival),
                         _audit(tenant, identifier, "arrival.gate_entry", identity.get("uid"),
                                {"vehicle_no": vehicle, "lr_no": lr_no, "packages": packages, "flags": flags})],
                        [check("arrivals", identifier, None)])
    return arrival


def open_arrivals(tenant: str) -> list[dict[str, Any]]:
    rows = [r for r in get_store().query_docs("arrivals", {"tenant_id": tenant}) if r.get("status") == OPEN]
    return sorted(rows, key=lambda r: r.get("arrived_ts", 0))


def resolve_arrival(tenant: str, arrival_id: str | None) -> dict[str, Any] | None:
    """The vehicle this receipt is for: the one named, or the only vehicle waiting at the dock."""
    if arrival_id:
        row = get_store().get_doc("arrivals", arrival_id)
        if not row or row.get("tenant_id") != tenant or row.get("status") != OPEN:
            raise HTTPException(409, "That vehicle is not waiting at the dock.")
        return row
    waiting = open_arrivals(tenant)
    return waiting[0] if len(waiting) == 1 else None


def arrival_document(arrival: dict[str, Any]) -> dict[str, Any] | None:
    return get_store().get_doc("documents", arrival["document_id"]) if arrival.get("document_id") else None


def context_lines(tenant: str) -> list[str]:
    """What the supervisor's voice agent knows about vehicles waiting at the dock."""
    waiting = open_arrivals(tenant)
    if not waiting:
        return []
    lines = ["Vehicles waiting at the dock (reported by drivers at gate entry):"]
    for a in waiting[:5]:
        lines.append(f"- arrival_id {a['id']}: vehicle {a['vehicle_no']}, supplier {a['supplier']}, LR {a['lr_no']}, "
                     f"{a['packages']} packages on LR, seal number {a.get('seal_no') or 'not reported'}"
                     + (", e-way bill missing" if "eway_bill_missing" in a.get("flags", []) else ""))
    lines.append("Before counting, ask whether the seal is intact or broken and pass operational_details.seal_status "
                 "(intact, broken or no_seal) with arrival_id in submit_task. Compare the count with the LR packages.")
    return lines


# --- Routing of exceptions --------------------------------------------------------------------------------------


def routing(arrival: dict[str, Any], document: dict[str, Any], received: int, damaged: int, seal: str,
            unit_price: Decimal | None) -> dict[str, Any]:
    expected = arrival.get("packages") or document.get("invoice_qty")
    expected = int(expected) if expected is not None else None
    short = max(expected - received, 0) if expected is not None else 0
    excess = max(received - expected, 0) if expected is not None else 0
    in_transit = seal == "broken"
    debit_qty = short if short and not in_transit else 0
    debit_value = (unit_price * debit_qty).quantize(Decimal(".01")) if unit_price is not None and debit_qty else None
    remarks = [f"Received {received} of {expected if expected is not None else '?'} packages"]
    if damaged:
        remarks.append(f"{damaged} damaged")
    if short:
        remarks.append(f"{short} short")
    if excess:
        remarks.append(f"{excess} excess")
    remarks.append({"intact": f"seal {arrival.get('seal_no') or ''} intact".replace("  ", " "),
                    "broken": f"seal {arrival.get('seal_no') or ''} broken".replace("  ", " "),
                    "no_seal": "vehicle had no seal"}[seal])
    return {
        "arrival_id": arrival["id"], "lr_no": arrival["lr_no"], "vehicle_no": arrival["vehicle_no"],
        "lr_packages": expected, "short": short, "excess": excess, "seal_status": seal,
        "debit_note_qty": debit_qty, "debit_note_value": str(debit_value) if debit_value is not None else None,
        "transporter_claim": bool(damaged or (short and in_transit)),
        "transporter": arrival.get("transporter"),
        "remarks": ", ".join(remarks) + ".",
    }


def routing_sentence(route: dict[str, Any]) -> str:
    parts = [route["remarks"]]
    if route["debit_note_qty"]:
        parts.append(f"Debit note draft to the supplier for {route['debit_note_qty']} short"
                     + (f", ₹{route['debit_note_value']}" if route.get("debit_note_value") else "") + ".")
    if route["transporter_claim"]:
        parts.append("Claim draft to the transporter" + (f" {route['transporter'].rstrip('.')}" if route.get("transporter") else "") + ".")
    if route["debit_note_qty"] or route["transporter_claim"]: parts.append("Responsibility is a draft suggestion; the manager must review the party and claim amount.")
    return " ".join(parts)


# --- Proof of delivery ------------------------------------------------------------------------------------------


def pod_writes(task: dict[str, Any], gr_number: str) -> list[Any]:
    """Writes that close the arrival and issue the POD, committed together with the goods receipt."""
    route = task["entities"].get("arrival")
    if not route:
        return []
    store = get_store()
    arrival = store.get_doc("arrivals", route["arrival_id"]) or {}
    ent = task["entities"]
    pod_id = "POD-" + task["task_id"].removeprefix("task-").upper()[:16]
    pod = {
        "id": pod_id, "tenant_id": task["tenant_id"], "task_id": task["task_id"], "arrival_id": route["arrival_id"],
        "gr_number": gr_number, "vehicle_no": route["vehicle_no"], "lr_no": route["lr_no"], "supplier": ent["supplier"],
        "transporter": route.get("transporter"), "lr_packages": route["lr_packages"],
        "received": ent["cartons_received"], "damaged": ent["cartons_damaged"], "short": route["short"],
        "excess": route.get("excess", 0), "seal_no": arrival.get("seal_no"), "seal_status": route["seal_status"],
        "remarks": route["remarks"], "debit_note_qty": route["debit_note_qty"],
        "transporter_claim": route["transporter_claim"], "status": "awaiting_driver", "issued_at": now(),
        "supervisor_uid": task.get("created_by"), "driver_uid": arrival.get("driver_uid"),
        "driver_name": arrival.get("driver_name"), "created_by": arrival.get("driver_uid"),
    }
    closed = {**arrival, "status": "unloaded", "pod_id": pod_id, "task_id": task["task_id"], "unloaded_at": now()}
    writes = [put("pods", pod_id, pod), put("arrivals", route["arrival_id"], closed)]
    if arrival.get("driver_uid"):
        key = "ntf-pod-" + pod_id.lower()
        writes.append(put("notification_outbox", key, {
            "id": key, "tenant_id": task["tenant_id"], "task_id": task["task_id"], "plan_version": task["plan"]["version"],
            "created_by": task.get("created_by"), "recipient_uid": arrival["driver_uid"], "event": "pod_ready",
            "channel": "in_app", "status": "pending", "attempts": 0, "retry_at": time.time(), "created_at": time.time(),
            "lease_until": 0, "read_at": None, "pod_id": pod_id}))
    return writes


def render_pod_pdf(pod: dict[str, Any]) -> bytes:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    styles = getSampleStyleSheet()
    buf = io.BytesIO()
    rows = [
        ["Goods receipt", pod["gr_number"]], ["Vehicle", pod["vehicle_no"]], ["LR / bilty", pod["lr_no"]],
        ["Supplier", pod["supplier"]], ["Transporter", pod.get("transporter") or "—"],
        ["Packages on LR", str(pod.get("lr_packages") if pod.get("lr_packages") is not None else "—")],
        ["Received", str(pod["received"])], ["Damaged", str(pod["damaged"])], ["Short", str(pod["short"])],
        ["Seal", f"{pod.get('seal_no') or '—'} · {pod['seal_status'].replace('_', ' ')}"],
        ["Issued", pod["issued_at"][:19].replace("T", " ") + " UTC"],
    ]
    if pod.get("acknowledged_at"):
        rows.append(["Driver", f"{pod.get('driver_name') or 'Driver'} {pod['status'].replace('_', ' ')} at {pod['acknowledged_at'][:19].replace('T', ' ')} UTC"])
        if pod.get("driver_note"):
            rows.append(["Driver note", pod["driver_note"]])
    table = Table(rows, colWidths=[130, 360])
    table.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.4, colors.grey), ("FONT", (0, 0), (0, -1), "Helvetica-Bold"),
                               ("VALIGN", (0, 0), (-1, -1), "TOP")]))
    story = [Paragraph(f"Proof of delivery {pod['id']}", styles["Title"]), table, Spacer(1, 14),
             Paragraph("<b>Receiver's remarks</b>", styles["Heading3"]), Paragraph(pod["remarks"], styles["BodyText"])]
    if pod.get("debit_note_qty"):
        story.append(Paragraph(f"Shortage of {pod['debit_note_qty']} with seal intact: debit note draft raised to the supplier.", styles["BodyText"]))
    if pod.get("transporter_claim"):
        story.append(Paragraph("Damage or seal exception: claim draft raised to the transporter.", styles["BodyText"]))
    SimpleDocTemplate(buf, pagesize=A4, title=pod["id"]).build(story)
    return buf.getvalue()


def acknowledge_pod(pod_id: str, identity: dict[str, Any], decision: str, note: str | None = None) -> dict[str, Any]:
    if decision not in {"accepted", "disputed"}:
        raise HTTPException(422, "Choose accepted or disputed")
    store = get_store()
    pod = store.get_doc("pods", pod_id)
    if not pod or pod.get("tenant_id") != identity["tenant_id"]:
        raise HTTPException(404, "Proof of delivery not found")
    if pod.get("driver_uid") and pod["driver_uid"] != identity.get("uid"):
        raise HTTPException(403, "Only the driver of this vehicle can sign the proof of delivery")
    if pod["status"] != "awaiting_driver":
        return pod
    if decision == "disputed" and not str(note or "").strip():
        raise HTTPException(422, "Explain what needs to be reviewed before disputing the delivery")
    arrival = store.get_doc("arrivals", pod["arrival_id"]) or {}
    at = time.time()
    signed = {**pod, "status": decision, "acknowledged_at": now(), "driver_note": (note or "").strip()[:300] or None}
    gate_out = {**arrival, "status": "gated_out" if decision == "accepted" else "disputed",
                "detention_minutes": round((at - arrival.get("arrived_ts", at)) / 60)}
    if decision == "accepted":
        gate_out["gate_out_at"] = now()
    from gateway.delivery_case import ensure_case,packet
    task=store.get_doc('tasks',pod['task_id'])
    case=ensure_case(task) if task else None
    writes=[put("pods", pod_id, signed), put("arrivals", pod["arrival_id"], gate_out),
            _audit(pod["tenant_id"], pod_id, f"pod.{decision}", identity.get("uid"),
                   {"arrival_id": pod["arrival_id"], "detention_minutes": gate_out["detention_minutes"], "note": signed["driver_note"]})]
    fences=[check("pods",pod_id,{"status":"awaiting_driver"})]
    if case:
        changed={**case,'revision':case['revision']+1,'history':[*case['history'],{'event':'driver_'+decision,'actor':identity['uid'],'at':now(),'note':signed['driver_note']}]}
        snapshot=packet(task,changed);snapshot['pod']=signed
        writes.extend([put('delivery_cases',task['task_id'],changed),put('delivery_packets',snapshot['id'],snapshot)])
        fences.append(check('delivery_cases',task['task_id'],{'revision':case['revision']}))
    ok=store.atomic_commit(writes,fences)
    if not ok:
        raise HTTPException(409,"Delivery changed while signing. Review it and try again.")
    return {**signed, "detention_minutes": gate_out["detention_minutes"]}


def reject_arrival(arrival_id: str, identity: dict[str, Any], reason: str) -> dict[str, Any]:
    """Refuse a vehicle before unloading (wrong supplier, broken seal, no documents)."""
    if identity.get("job_role") == "Driver" and identity.get("access_role") == "employee":
        raise HTTPException(403, "Drivers cannot refuse their own vehicle")
    reason = (reason or "").strip()
    if not reason:
        raise HTTPException(422, "Give the reason for refusing the vehicle")
    store = get_store()
    arrival = store.get_doc("arrivals", arrival_id)
    if not arrival or arrival.get("tenant_id") != identity["tenant_id"]:
        raise HTTPException(404, "Vehicle not found")
    if arrival["status"] != OPEN:
        raise HTTPException(409, "This vehicle is no longer waiting at the dock")
    refused = {**arrival, "status": "refused", "refused_reason": reason[:300], "refused_by": identity.get("uid"), "refused_at": now()}
    store.atomic_commit([put("arrivals", arrival_id, refused),
                         _audit(arrival["tenant_id"], arrival_id, "arrival.refused", identity.get("uid"), {"reason": reason[:300]})],
                        [check("arrivals", arrival_id, {"status": OPEN})])
    return refused


# --- HTTP API ---------------------------------------------------------------------------------------------------


async def announce_to_dock(arrival: dict[str, Any]) -> None:
    """Tell supervisors with an open voice session that a vehicle reached the dock."""
    from voice.driver_agent import DRIVER_SESSIONS
    from voice.live_agent import _SESSIONS_BY_ID

    text = (f"A vehicle reached the dock: arrival_id {arrival['id']}, vehicle {arrival['vehicle_no']}, supplier "
            f"{arrival['supplier']}, LR {arrival['lr_no']}, {arrival['packages']} packages on the LR"
            + (", e-way bill missing" if "eway_bill_missing" in arrival.get("flags", []) else "")
            + ". Tell the supervisor in one short sentence. When they count it, ask whether the seal is intact or broken "
              "and pass arrival_id and operational_details.seal_status in submit_task.")
    for sid, sess in list(_SESSIONS_BY_ID.items()):
        if sess.tenant_id == arrival["tenant_id"] and sid not in DRIVER_SESSIONS:
            try:
                await sess.inject_event(text)
            except Exception:
                pass


async def announce_pod_to_driver(pod: dict[str, Any]) -> None:
    from voice.live_agent import notify_task_outcome

    await notify_task_outcome(pod["arrival_id"], (
        f"The proof of delivery {pod['id']} is ready. Receiver's remarks: {pod['remarks']}"
        + (" A debit note draft goes to the supplier for the shortage." if pod.get("debit_note_qty") else "")
        + (" A claim draft goes to the transporter." if pod.get("transporter_claim") else "")
        + " Read the remarks to the driver and ask whether they accept."))


async def _broadcast(event: dict[str, Any]) -> None:
    from gateway.main import ws_manager

    await ws_manager.broadcast(event)


@router.post("/api/arrivals")
async def post_arrival(data: dict[str, Any], request: Request) -> dict[str, Any]:
    member = _identity(request)
    document = None
    if data.get("document_id"):
        document = get_store().get_doc("documents", str(data["document_id"]))
        from gateway.identity import can_access_record
        if not document or document.get("tenant_id") != member["tenant_id"] or not can_access_record(member, document):
            raise HTTPException(404, "Document not found")
    result = create_arrival(member, data, document)
    if result.get("needs_clarification"):
        raise HTTPException(422, result["question"], headers={'X-Bolo-Missing-Field':result['missing_field']})
    await _broadcast({"type": "arrival", "tenant_id": member["tenant_id"], "arrival": result})
    await announce_to_dock(result)
    return result


@router.get("/api/arrivals")
def list_arrivals(request: Request, scope: str = "open") -> list[dict[str, Any]]:
    member = _identity(request)
    rows = get_store().query_docs("arrivals", {"tenant_id": member["tenant_id"]})
    if scope == "mine" or member.get("job_role") == "Driver" and member.get("access_role") == "employee":
        rows = [r for r in rows if r.get("driver_uid") == member.get("uid")]
    elif scope == "open":
        rows = [r for r in rows if r.get("status") == OPEN]
    rows = sorted(rows, key=lambda r: r.get("arrived_ts", 0), reverse=True)[:50]
    pods = {r["id"]: get_store().get_doc("pods", r["pod_id"]) for r in rows if r.get("pod_id")}
    return [{**r, "pod": pods.get(r["id"])} for r in rows]


@router.post("/api/arrivals/{arrival_id}/refuse")
async def refuse_arrival(arrival_id: str, data: dict[str, Any], request: Request) -> dict[str, Any]:
    member = _identity(request)
    result = reject_arrival(arrival_id, member, str(data.get("reason") or ""))
    await _broadcast({"type": "arrival", "tenant_id": member["tenant_id"], "arrival": result})
    return result


def _pod_for(pod_id: str, member: dict[str, Any]) -> dict[str, Any]:
    pod = get_store().get_doc("pods", pod_id)
    if not pod or pod.get("tenant_id") != member["tenant_id"]:
        raise HTTPException(404, "Proof of delivery not found")
    involved = member.get("uid") in {pod.get("driver_uid"), pod.get("supervisor_uid")}
    if not involved:
        from gateway.identity import can_access_record
        if member.get("access_role") not in {"admin", "owner"} and not can_access_record(member, {"created_by": pod.get("supervisor_uid")}):
            raise HTTPException(403, "Not your delivery")
    return pod


@router.get("/api/pods/{pod_id}")
def get_pod(pod_id: str, request: Request) -> dict[str, Any]:
    return _pod_for(pod_id, _identity(request))


@router.get("/api/pods/{pod_id}/pdf")
def get_pod_pdf(pod_id: str, request: Request) -> Response:
    pod = _pod_for(pod_id, _identity(request))
    task=get_store().get_doc('tasks',pod['task_id'])
    if task:
        from gateway.delivery_case import ensure_case,packet
        from gateway.receiving_pdf import render_packet_document
        state=ensure_case(task);snapshot=packet(task,state);snapshot['pod']=pod
        content=render_packet_document(snapshot,'pod')
    else: content=render_pod_pdf(pod)
    return Response(content, media_type="application/pdf",
                    headers={"Content-Disposition": f'inline; filename="{pod_id}.pdf"'})


@router.post("/api/pods/{pod_id}/acknowledge")
async def post_pod_ack(pod_id: str, data: dict[str, Any], request: Request) -> dict[str, Any]:
    member = _identity(request)
    result = acknowledge_pod(pod_id, member, str(data.get("decision") or ""), data.get("note"))
    await _broadcast({"type": "pod", "tenant_id": member["tenant_id"], "pod": result})
    return result
