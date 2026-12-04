"""Policy ADK LlmAgent and code-enforced policy rules (SPEC.md sections 5, 5A, 14.4)."""

from __future__ import annotations

from typing import Any

from google.adk.agents import LlmAgent
from google.adk.tools import FunctionTool

from agents.callbacks import authorize_tool_call
from agents.contracts import PolicyDecision, TaskEntities
from agents.firestore_schema import InMemoryFirestoreStore, get_store
from agents.model_config import get_model_id, load_policies_config
from executor.audit import write_audit_event
from mcp.data_server import check_duplicate, lookup_po, lookup_supplier


def search_sop(tenant_id: str, task_id: str, topic: str) -> str:
    """Return SOP clause text for a policy topic."""
    authorize_tool_call(agent_name="Policy", tool_name="search_sop", tenant_id=tenant_id, task_id=task_id)
    policies = load_policies_config()
    rules = policies.get("rules", {})
    if topic in rules:
        return str(rules[topic].get("sop_clause", ""))
    return "SOP-0: Standard warehouse goods receipt procedure."


def check_limits(tenant_id: str, task_id: str, claim_value_inr: float) -> dict[str, Any]:
    """Check claim value against config/policies.yaml threshold."""
    authorize_tool_call(agent_name="Policy", tool_name="check_limits", tenant_id=tenant_id, task_id=task_id)
    policies = load_policies_config()
    limit = float(policies.get("claim_limit_inr", 10000))
    return {"exceeds_limit": claim_value_inr > limit, "limit_inr": limit}


def build_policy_agent() -> LlmAgent:
    """Construct the ADK Policy LlmAgent."""
    return LlmAgent(
        name="Policy",
        model=get_model_id("flash"),
        instruction=(
            "You are Bolo's Policy agent. Explain policy verdicts and cite SOP clauses "
            "from search_sop. Code-enforced limits are authoritative."
        ),
        tools=[
            FunctionTool(check_limits),
            FunctionTool(check_duplicate),
            FunctionTool(search_sop),
            FunctionTool(lookup_supplier),
            FunctionTool(lookup_po),
        ],
    )


def evaluate_policy(
    *,
    tenant_id: str,
    task_id: str,
    entities: TaskEntities,
    challan_qty: int | None = None,
    store: InMemoryFirestoreStore | None = None,
) -> PolicyDecision:
    """Evaluate code-enforced policy rules from config/policies.yaml."""
    target_store = store or get_store()
    policies = load_policies_config()
    rules = policies.get("rules", {})

    conf_threshold = float(policies.get("confidence_threshold", 0.8))
    over_factor = float(policies.get("over_receipt_factor", 1.1))
    claim_limit = float(policies.get("claim_limit_inr", 10000))
    claim_rate = float(policies.get("claim_rate", 1.0))
    dup_window = int(policies.get("duplicate_window_hours", 24))

    reasons: list[str] = []

    # 1. Low-confidence check
    low_fields = [k for k, v in entities.confidence.items() if v < conf_threshold]
    if low_fields:
        reasons.append(
            f"{rules.get('low_confidence', {}).get('sop_clause', 'SOP-1')}: low confidence on {', '.join(low_fields)}"
        )
        decision = PolicyDecision(verdict="block", reasons=reasons, claim_value_inr=None)
        write_audit_event(
            tenant_id=tenant_id,
            task_id=task_id,
            actor="agent",
            event="policy.evaluated",
            after=decision.model_dump(),
            store=target_store,
        )
        return decision

    # 2. Look up PO and calculate claim value
    po = lookup_po(tenant_id=tenant_id, task_id=task_id, po_ref=entities.po_ref, supplier_id=entities.supplier_id)
    unit_price = float(po["unit_price"]) if po else 4200.0
    ordered_qty = int(po["ordered_qty"]) if po else 30
    claim_inr = round(entities.cartons_damaged * unit_price * claim_rate, 2)

    # 3. Over-receipt block
    if entities.cartons_received > ordered_qty * over_factor:
        reasons.append(
            f"{rules.get('over_receipt', {}).get('sop_clause', 'SOP-2')}: "
            f"received {entities.cartons_received} > {ordered_qty} x {over_factor}"
        )
        decision = PolicyDecision(verdict="block", reasons=reasons, claim_value_inr=claim_inr)
        write_audit_event(
            tenant_id=tenant_id,
            task_id=task_id,
            actor="agent",
            event="policy.evaluated",
            after=decision.model_dump(),
            store=target_store,
        )
        return decision

    needs_approval = False

    # 4. Claim limit check
    if claim_inr > claim_limit:
        needs_approval = True
        reasons.append(rules.get("claim_limit", {}).get("sop_clause", "SOP-7: claims above ₹10,000 need manager approval"))

    # 5. Duplicate check
    dup = check_duplicate(
        tenant_id=tenant_id,
        task_id=task_id,
        supplier=entities.supplier,
        po_ref=entities.po_ref,
        cartons_received=entities.cartons_received,
        window_hours=dup_window,
        store=target_store,
    )
    if dup["is_duplicate"]:
        needs_approval = True
        reasons.append(
            f"{rules.get('duplicate', {}).get('sop_clause', 'SOP-4')}: possible duplicate of {dup['matching_task_id']}"
        )

    # 6. Quantity mismatch vs challan photo
    if challan_qty is not None and challan_qty != entities.cartons_received:
        needs_approval = True
        reasons.append(
            f"{rules.get('quantity_mismatch', {}).get('sop_clause', 'SOP-5')}: "
            f"quantity_mismatch (spoken {entities.cartons_received} vs challan {challan_qty})"
        )

    verdict = "needs_approval" if needs_approval else "ok"
    decision = PolicyDecision(verdict=verdict, reasons=reasons, claim_value_inr=claim_inr)
    write_audit_event(
        tenant_id=tenant_id,
        task_id=task_id,
        actor="agent",
        event="policy.evaluated",
        after=decision.model_dump(),
        store=target_store,
    )
    return decision
