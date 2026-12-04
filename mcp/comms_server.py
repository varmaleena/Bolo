"""bolo-comms-mcp: approval requests, notifications, and reminder tools."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any

from agents.runtime import demo_data_allowed
from agents.firestore_schema import Collections, InMemoryFirestoreStore, get_store
from executor.audit import write_audit_event


def request_approval(
    *,
    tenant_id: str,
    task_id: str,
    payload: dict[str, Any],
    store: InMemoryFirestoreStore | None = None,
) -> dict[str, Any]:
    """Create a pending approval record in approvals/{id} and audit it."""
    if not tenant_id or not task_id:
        raise ValueError("tenant_id and task_id are required")
    target_store = store or get_store()
    approval_id = f"apr-{uuid.uuid4().hex[:10]}"
    doc = {
        "id": approval_id,
        "tenant_id": tenant_id,
        "task_id": task_id,
        "requested_at": datetime.now(timezone.utc).isoformat(),
        "payload": payload,
        "status": "pending",
        "approver": None,
        "decided_at": None,
        "reason": None,
    }
    target_store.set_doc(Collections.APPROVALS, approval_id, doc)
    write_audit_event(
        tenant_id=tenant_id,
        task_id=task_id,
        actor="agent",
        event="approval.requested",
        after={"approval_id": approval_id, "claim_inr": payload.get("claim_value_inr")},
        store=target_store,
    )
    return doc


def send_notification(
    *,
    tenant_id: str,
    task_id: str,
    recipient: str,
    channel: str,
    content: dict[str, Any],
    store: InMemoryFirestoreStore | None = None,
) -> dict[str, Any]:
    """Persist a notification event to notifications/{id}."""
    target_store = store or get_store()
    notif_id = f"ntf-{uuid.uuid4().hex[:10]}"
    doc = {
        "id": notif_id,
        "tenant_id": tenant_id,
        "task_id": task_id,
        "recipient": recipient,
        "channel": channel,
        "content": content,
        "status": "sent" if demo_data_allowed() else "recorded_not_delivered",
        "sent_at": datetime.now(timezone.utc).isoformat(),
        "acked_at": None,
    }
    target_store.set_doc(Collections.NOTIFICATIONS, notif_id, doc)
    return doc
