"""Phase 5 + 5B acceptance tests: Voice tools, read_challan, barge-in, confidence gate, and NotificationService."""

from __future__ import annotations

import asyncio

from agents.firestore_schema import Collections, InMemoryFirestoreStore
from gateway.notifier import NotificationService, WebPushAdapter
from mcp.comms_server import request_approval
from voice.challan import read_challan
from voice.live_tools import (
    build_live_connect_config,
    build_live_tool_declarations,
    check_supplier_confidence,
    format_read_back,
)
from voice.session_manager import VoiceSessionState


def test_live_connect_config_and_tools():
    tools = build_live_tool_declarations()
    decl_names = {d.name for d in tools[0].function_declarations}
    assert decl_names == {
        "submit_task",
        "apply_correction",
        "read_back",
        "confirm",
        "undo",
        "get_status",
        "read_challan",
    }
    cfg = build_live_connect_config(resumption_handle="resume-123")
    assert cfg.session_resumption.handle == "resume-123"
    assert cfg.input_audio_transcription is not None
    assert cfg.output_audio_transcription is not None


def test_challan_read_mismatch_and_barge_in():
    challan = read_challan("demo_sharma_traders_challan.jpg")
    assert challan.supplier == "Sharma Traders"
    assert challan.po_ref == "PO-2026-001"
    assert challan.invoice_qty == 25

    sess = VoiceSessionState(session_id="s-1")
    sess.challan = challan
    sess.speaking = True

    # Spoken 28 vs challan 25 -> explicit mismatch message
    mismatch = sess.check_challan_mismatch(28)
    assert mismatch is not None and "25" in mismatch and "28" in mismatch

    # Barge-in stops speaking immediately
    barge = sess.handle_barge_in()
    assert barge["interrupted"] is True
    assert barge["was_speaking"] is True
    assert sess.speaking is False

    # Latency tracking p50/p95
    for ms in (420, 510, 680):
        stats = sess.record_voice_latency(ms)
    assert stats["p50_ms"] == 510
    assert stats["p95_ms"] >= 510


def test_confidence_gate_and_read_back():
    # Ambiguous supplier -> targeted clarification, never a guess
    clarify = check_supplier_confidence(
        tenant_id="demo-warehouse",
        task_id="t-1",
        supplier_query="Sharma",
        confidence={"supplier": 0.65},
    )
    assert clarify["needs_clarification"] is True
    assert "ya" in clarify["question"]

    # High confidence exact match
    ok = check_supplier_confidence(
        tenant_id="demo-warehouse",
        task_id="t-1",
        supplier_query="Sharma Traders",
        confidence={"supplier": 0.95},
    )
    assert ok["needs_clarification"] is False
    assert ok["matched"]["name"] == "Sharma Traders"

    # Read-back sentence
    store = InMemoryFirestoreStore()
    store.set_doc(
        Collections.TASKS,
        "t-rb",
        {
            "task_id": "t-rb",
            "tenant_id": "demo-warehouse",
            "entities": {
                "supplier": "Sharma Traders",
                "supplier_id": "sup-001",
                "cartons_received": 28,
                "cartons_damaged": 3,
                "po_ref": "PO-2026-001",
                "language": "hi-Latn",
                "confidence": {"supplier": 0.95},
            },
        },
    )
    rb = format_read_back(tenant_id="demo-warehouse", task_id="t-rb", store=store)
    assert "28 carton" in rb["sentence"]
    assert "3 damaged" in rb["sentence"]
    assert "₹12,600" in rb["sentence"]


def test_notification_reminder_and_escalation_timers():
    store = InMemoryFirestoreStore()
    pushed: list[dict] = []

    async def _run() -> None:
        svc = NotificationService(
            adapter=WebPushAdapter(broadcaster=pushed.append),
            store=store,
        )
        apr = request_approval(
            tenant_id="demo-warehouse",
            task_id="t-notif",
            payload={"claim_value_inr": 12600},
            store=store,
        )
        await svc.notify(
            tenant_id="demo-warehouse",
            task_id="t-notif",
            recipient="manager",
            title="Approval Needed",
            body="Claim ₹12,600",
            data={"approval_id": apr["id"]},
        )
        svc.schedule_approval_timers(
            tenant_id="demo-warehouse",
            task_id="t-notif",
            approval_id=apr["id"],
            reminder_delay_s=0.05,
            escalation_delay_s=0.12,
        )
        await asyncio.sleep(0.25)

    asyncio.run(_run())
    titles = [p["title"] for p in pushed]
    assert "Approval Needed" in titles
    assert "Reminder: Approval Pending" in titles
    assert "Escalation: Unanswered Approval" in titles
