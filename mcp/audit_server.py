"""bolo-audit-mcp: parameterised audit write/query and supplier scorecard tools."""

from __future__ import annotations

from typing import Any

from agents.runtime import demo_data_allowed
from agents.firestore_schema import Collections, InMemoryFirestoreStore, get_store
from executor.audit import write_audit_event


def write_audit(
    *,
    tenant_id: str,
    task_id: str,
    actor: str,
    event: str,
    before: Any = None,
    after: Any = None,
    store: InMemoryFirestoreStore | None = None,
) -> dict[str, Any]:
    return write_audit_event(
        tenant_id=tenant_id,
        task_id=task_id,
        actor=actor,
        event=event,
        before=before,
        after=after,
        store=store,
    )


def query_audit(
    *,
    tenant_id: str,
    task_id: str,
    min_claim_inr: float | None = None,
    event_prefix: str | None = None,
    store: InMemoryFirestoreStore | None = None,
) -> list[dict[str, Any]]:
    """Parameterised audit & task claim query (never free-form SQL)."""
    if not tenant_id or not task_id:
        raise ValueError("tenant_id and task_id are required")
    target_store = store or get_store()
    from gateway.identity import scoped_rows
    if min_claim_inr is not None:
        tasks = scoped_rows(target_store.query_docs(Collections.TASKS, {"tenant_id": tenant_id}))
        return [
            t for t in tasks if (t.get("claim_inr") or 0.0) >= min_claim_inr and (demo_data_allowed() or (t.get("runtime") == "first_party" and t.get("status") == "done"))
        ]
    events = scoped_rows(target_store.query_docs(Collections.AUDIT, {"tenant_id": tenant_id}))
    if event_prefix:
        events = [e for e in events if str(e.get("event", "")).startswith(event_prefix)]
    return events
