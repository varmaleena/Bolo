"""A2A AgentCard and Gemini Enterprise integration endpoints (SPEC.md section 8)."""

from __future__ import annotations

import os
import uuid
from typing import Any

from a2a.types import AgentCapabilities, AgentCard, AgentInterface, AgentSkill
from fastapi import APIRouter, Request
from google.protobuf.json_format import MessageToDict

from agents.insights import supplier_scorecard
from mcp.audit_server import query_audit

a2a_router = APIRouter()


def build_bolo_agent_card(base_url: str = "http://127.0.0.1:8000") -> AgentCard:
    """Build the A2A AgentCard (a2a-sdk==1.2.3 protobuf) for Gemini Enterprise registration."""
    return AgentCard(
        name="Bolo Warehouse Assistant",
        description=(
            "Voice-driven Hinglish/Tamil/English agent that executes goods receipts, "
            "damage claims, manager approvals, and shortage logging across ERP, Gmail, and Sheets."
        ),
        supported_interfaces=[
            AgentInterface(url=f"{base_url.rstrip('/')}/a2a", protocol_binding="JSONRPC")
        ],
        version="1.0.0",
        capabilities=AgentCapabilities(streaming=True, push_notifications=True),
        default_input_modes=["text/plain", "application/json"],
        default_output_modes=["text/plain", "application/json"],
        skills=[
            AgentSkill(
                id="goods_receipt_claim",
                name="Goods Receipt & Damage Claim",
                description="Create ERP goods receipt, draft/send supplier claim email, log to Sheets.",
                tags=["warehouse", "erp", "gmail", "sheets"],
            ),
            AgentSkill(
                id="audit_by_asking",
                name="Audit By Asking",
                description="Answer parameterised audit & supplier damage scorecard queries from Firestore.",
                tags=["audit", "insights", "compliance"],
            ),
        ],
    )


@a2a_router.get("/.well-known/agent-card.json")
def get_agent_card(request: Request = None) -> dict[str, Any]:  # type: ignore[assignment]
    """Expose A2A AgentCard for Gemini Enterprise discovery, with this deployment's public URL."""
    base = os.getenv("BOLO_PUBLIC_URL")
    if not base and request is not None:
        proto = request.headers.get("x-forwarded-proto", request.url.scheme)
        base = f"{proto}://{request.headers.get('host', request.url.netloc)}"
    card = build_bolo_agent_card(base) if base else build_bolo_agent_card()
    return MessageToDict(card, preserving_proto_field_name=True)


def _query_text(params: dict[str, Any]) -> str:
    """Read the question from an A2A message/send request (message.parts[].text) or a simple {query} body."""
    if params.get("query") or params.get("text"):
        return str(params.get("query") or params.get("text"))
    message = params.get("message") or {}
    texts = [str(p.get("text", "")) for p in message.get("parts", []) if isinstance(p, dict) and p.get("text")]
    return " ".join(texts)


def _a2a_message(text: str, data: dict[str, Any]) -> dict[str, Any]:
    """An A2A agent Message: a readable answer plus the structured rows."""
    return {
        "kind": "message",
        "role": "agent",
        "messageId": f"bolo-{uuid.uuid4().hex[:12]}",
        "parts": [{"kind": "text", "text": text}, {"kind": "data", "data": data}],
    }


@a2a_router.post("/a2a")
def handle_a2a_message(payload: dict[str, Any]) -> dict[str, Any]:
    """Handle A2A JSON-RPC message/send for audit-by-asking and status queries."""
    req_id = payload.get("id", "1")
    params = payload.get("params") or {}
    query_text = _query_text(params).lower()
    tenant_id = str(params.get("tenant_id") or "demo-warehouse")

    if "scorecard" in query_text or "highest damage" in query_text:
        rows = supplier_scorecard(tenant_id=tenant_id, task_id="a2a-insights")
        if rows:
            top = rows[0]
            text = (
                f"Highest damage rate: {top.get('supplier')} "
                f"({round(100 * float(top.get('damage_rate', 0)), 1)}% of cartons damaged)."
            )
        else:
            text = "No completed deliveries yet."
        data = {"type": "supplier_scorecard", "rows": rows}
        return {"jsonrpc": "2.0", "id": req_id, "result": {**data, **_a2a_message(text, data)}}

    min_inr = 10000.0 if "10,000" in query_text or "10000" in query_text else 0.0
    claims = query_audit(tenant_id=tenant_id, task_id="a2a-insights", min_claim_inr=min_inr)
    total = sum(float(c.get("claim_inr") or 0) for c in claims)
    text = (
        f"Bolo filed {len(claims)} claim(s)"
        + (f" above ₹{int(min_inr):,}" if min_inr else "")
        + f", total ₹{int(total):,}."
        + "".join(
            f" {c.get('supplier', 'Supplier')}: ₹{int(float(c.get('claim_inr') or 0)):,} ({c.get('status', '')})."
            for c in claims[:5]
        )
    )
    data = {"type": "audit_claims", "count": len(claims), "claims": claims}
    return {"jsonrpc": "2.0", "id": req_id, "result": {**data, **_a2a_message(text, data)}}
