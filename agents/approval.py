"""ApprovalGate custom ADK BaseAgent and approval resolution handler (SPEC.md sections 5A & 8)."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, AsyncGenerator, Literal

from google.adk.agents import BaseAgent
from google.adk.agents.invocation_context import InvocationContext
from google.adk.events import Event

from agents.contracts import PolicyDecision, TaskEntities
from agents.firestore_schema import Collections, InMemoryFirestoreStore, get_store
from executor.audit import write_audit_event
from mcp.comms_server import request_approval, send_notification


class ApprovalGate(BaseAgent):
    """Custom ADK BaseAgent that pauses workflow when Policy verdict is needs_approval."""

    async def _run_async_impl(self, ctx: InvocationContext) -> AsyncGenerator[Event, None]:
        state = ctx.session.state
        policy_raw = state.get("policy") or {}
        if policy_raw.get("verdict") == "needs_approval":
            state["status"] = "awaiting_approval"
        yield Event(author=self.name)


def trigger_approval_gate(
    *,
    tenant_id: str,
    task_id: str,
    entities: TaskEntities,
    decision: PolicyDecision,
    photo_uri: str | None = None,
    store: InMemoryFirestoreStore | None = None,
) -> dict[str, Any]:
    """Create a pending approval card and send manager push notification."""
    target_store = store or get_store()
    payload = {
        "supplier": entities.supplier,
        "po_ref": entities.po_ref,
        "cartons_received": entities.cartons_received,
        "cartons_damaged": entities.cartons_damaged,
        "claim_value_inr": decision.claim_value_inr,
        "reasons": decision.reasons,
        "photo_uri": photo_uri,
    }
    approval_doc = request_approval(
        tenant_id=tenant_id,
        task_id=task_id,
        payload=payload,
        store=target_store,
    )
    send_notification(
        tenant_id=tenant_id,
        task_id=task_id,
        recipient="manager",
        channel="web_push",
        content={"approval_id": approval_doc["id"], **payload},
        store=target_store,
    )
    task_doc = target_store.get_doc(Collections.TASKS, task_id) or {"task_id": task_id, "tenant_id": tenant_id}
    task_doc["status"] = "awaiting_approval"
    task_doc["approval_id"] = approval_doc["id"]
    target_store.set_doc(Collections.TASKS, task_id, task_doc)
    return approval_doc


def resolve_approval(
    *,
    tenant_id: str,
    approval_id: str,
    decision: Literal["approved", "rejected"],
    approver: str,
    reason: str = "",
    store: InMemoryFirestoreStore | None = None,
) -> dict[str, Any]:
    """Record manager decision on approvals/{id}, audit it, and update task status."""
    target_store = store or get_store()
    approval = target_store.get_doc(Collections.APPROVALS, approval_id)
    if not approval:
        raise KeyError(f"Approval {approval_id} not found")
    if approval.get("tenant_id") != tenant_id:
        raise PermissionError("Tenant mismatch on approval decision")

    before_status = approval["status"]
    updated = target_store.update_doc(
        Collections.APPROVALS,
        approval_id,
        {
            "status": decision,
            "approver": approver,
            "decided_at": datetime.now(timezone.utc).isoformat(),
            "reason": reason,
        },
    )
    task_id = approval["task_id"]
    target_store.update_doc(
        Collections.TASKS,
        task_id,
        {"status": "approved" if decision == "approved" else "rejected"},
    )
    write_audit_event(
        tenant_id=tenant_id,
        task_id=task_id,
        actor="manager",
        event=f"approval.{decision}",
        before={"status": before_status},
        after={"status": decision, "approver": approver, "reason": reason},
        store=target_store,
    )
    return updated
