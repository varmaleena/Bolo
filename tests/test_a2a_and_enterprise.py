"""Phase 6 acceptance tests: A2A AgentCard, audit-by-asking, and /api/approvals fallback."""

from __future__ import annotations

import asyncio

from agents.a2a_server import get_agent_card, handle_a2a_message
from agents.contracts import TaskEntities
from agents.firestore_schema import get_store
from agents.root_agent import resume_after_approval, run_text_task


def test_a2a_agent_card_and_audit_by_asking():
    store = get_store()
    store.reset()

    card = get_agent_card()
    assert card["name"] == "Bolo Warehouse Assistant"
    assert len(card["skills"]) == 2
    assert any(s["id"] == "audit_by_asking" for s in card["skills"])

    async def _seed_and_approve() -> None:
        entities = TaskEntities(
            supplier="Sharma Traders",
            supplier_id="sup-001",
            cartons_received=28,
            cartons_damaged=3,
            po_ref="PO-2026-001",
            language="hi-Latn",
            confidence={"supplier": 0.95},
        )
        res = await run_text_task(
            tenant_id="demo-warehouse",
            entities=entities,
            task_id="task-a2a-1",
            store=store,
        )
        assert res["status"] == "awaiting_approval"
        done = await resume_after_approval(
            tenant_id="demo-warehouse",
            task_id="task-a2a-1",
            approval_id=res["approval"]["id"],
            decision="approved",
            approver="Priya",
            store=store,
        )
        assert done["status"] == "done"

    asyncio.run(_seed_and_approve())

    # Audit-by-asking via A2A JSON-RPC
    resp = handle_a2a_message(
        {
            "jsonrpc": "2.0",
            "id": "q-1",
            "params": {"query": "Show every claim Bolo filed today above ₹10,000"},
        }
    )
    assert resp["result"]["type"] == "audit_claims"
    assert resp["result"]["count"] == 1
    assert resp["result"]["claims"][0]["claim_inr"] == 12600.0

    # Supplier scorecard via A2A JSON-RPC
    sc = handle_a2a_message(
        {
            "jsonrpc": "2.0",
            "id": "q-2",
            "params": {"query": "Which supplier has the highest damage rate?"},
        }
    )
    assert sc["result"]["type"] == "supplier_scorecard"
    assert sc["result"]["rows"][0]["supplier"] == "Sharma Traders"
