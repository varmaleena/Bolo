"""bolo-data-mcp: parameterised read tools for suppliers, POs, duplicates, and task state."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from difflib import SequenceMatcher
from typing import Any

from agents.runtime import demo_data_allowed
from agents.firestore_schema import Collections, InMemoryFirestoreStore, get_store

try:
    from rapidfuzz import fuzz as _rf_fuzz
except ImportError:
    _rf_fuzz = None


DEFAULT_SUPPLIERS = [
    {"id": "sup-001", "name": "Sharma Traders", "email": "claims@sharmatraders.example"},
    {"id": "sup-002", "name": "Sharma Textiles", "email": "sales@sharmatextiles.example"},
    {"id": "sup-003", "name": "Patel Packaging", "email": "billing@patelpack.example"},
    {"id": "sup-004", "name": "Deccan Steel Works", "email": "dispatch@deccansteel.example"},
    {"id": "sup-005", "name": "Kaveri Agro Supplies", "email": "orders@kaveriagro.example"},
]

DEFAULT_POS = {
    "PO-2026-001": {"po_ref": "PO-2026-001", "supplier_id": "sup-001", "ordered_qty": 30, "unit_price": 4200.0},
    "PO-2026-002": {"po_ref": "PO-2026-002", "supplier_id": "sup-002", "ordered_qty": 40, "unit_price": 2800.0},
    "PO-2026-003": {"po_ref": "PO-2026-003", "supplier_id": "sup-003", "ordered_qty": 50, "unit_price": 1500.0},
}


def _similarity(a: str, b: str) -> float:
    if _rf_fuzz is not None:
        return _rf_fuzz.ratio(a.lower(), b.lower()) / 100.0
    return SequenceMatcher(None, a.lower(), b.lower()).ratio()


def lookup_supplier(
    *,
    tenant_id: str,
    task_id: str,
    query_name: str,
    threshold: float = 0.85,
) -> dict[str, Any]:
    """Fuzzy-match supplier name against supplier master; return candidates if below threshold."""
    if not tenant_id or not task_id:
        raise ValueError("tenant_id and task_id are required")
    suppliers = DEFAULT_SUPPLIERS if demo_data_allowed() else get_store().query_docs("suppliers", {"tenant_id": tenant_id})
    if not suppliers:
        return {"matched": None, "score": 0, "needs_clarification": True, "candidates": [], "source": "not_configured"}
    scored = sorted(
        ((_similarity(query_name, s["name"]), s) for s in suppliers),
        key=lambda x: x[0],
        reverse=True,
    )
    best_score, best = scored[0]
    return {
        "matched": best if best_score >= threshold else None,
        "score": round(best_score, 3),
        "needs_clarification": best_score < threshold,
        "candidates": [s["name"] for _, s in scored[:2]],
    }


def lookup_po(
    *,
    tenant_id: str,
    task_id: str,
    po_ref: str | None = None,
    supplier_id: str | None = None,
) -> dict[str, Any] | None:
    """Look up an open PO by po_ref or supplier_id."""
    if not tenant_id or not task_id:
        raise ValueError("tenant_id and task_id are required")
    if not demo_data_allowed():
        rows = get_store().query_docs("purchase_orders", {"tenant_id": tenant_id})
        return next((row for row in rows if (po_ref and row.get("po_ref") == po_ref) or (not po_ref and supplier_id and row.get("supplier_id") == supplier_id)), None)
    if po_ref and po_ref in DEFAULT_POS:
        return dict(DEFAULT_POS[po_ref])
    if supplier_id:
        for po in DEFAULT_POS.values():
            if po["supplier_id"] == supplier_id:
                return dict(po)
    return None


def check_duplicate(
    *,
    tenant_id: str,
    task_id: str,
    supplier: str,
    po_ref: str | None,
    cartons_received: int,
    window_hours: int = 24,
    store: InMemoryFirestoreStore | None = None,
) -> dict[str, Any]:
    """Check whether a matching supplier + PO + quantity task exists within window_hours."""
    if not tenant_id or not task_id:
        raise ValueError("tenant_id and task_id are required")
    target_store = store or get_store()
    cutoff = datetime.now(timezone.utc) - timedelta(hours=window_hours)
    tasks = target_store.query_docs(Collections.TASKS, {"tenant_id": tenant_id})
    for t in tasks:
        if t.get("task_id") == task_id:
            continue
        ent = t.get("entities") or {}
        if (
            ent.get("supplier", "").lower() == supplier.lower()
            and ent.get("po_ref") == po_ref
            and ent.get("cartons_received") == cartons_received
        ):
            created_raw = t.get("created_at")
            if created_raw:
                created_dt = datetime.fromisoformat(created_raw)
                if created_dt >= cutoff:
                    return {"is_duplicate": True, "matching_task_id": t.get("task_id")}
    return {"is_duplicate": False, "matching_task_id": None}


def get_task_state(
    *,
    tenant_id: str,
    task_id: str,
    store: InMemoryFirestoreStore | None = None,
) -> dict[str, Any] | None:
    """Retrieve current task document for tenant_id + task_id."""
    if not tenant_id or not task_id:
        raise ValueError("tenant_id and task_id are required")
    target_store = store or get_store()
    doc = target_store.get_doc(Collections.TASKS, task_id)
    if doc and doc.get("tenant_id") != tenant_id:
        raise PermissionError("Tenant mismatch on task lookup")
    return doc
