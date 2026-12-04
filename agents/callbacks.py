"""Cross-cutting ADK controls: authorization, PII redaction, and cost metering (SPEC.md section 5A)."""

from __future__ import annotations

from typing import Any

from agents.firestore_schema import Collections, InMemoryFirestoreStore, get_store
from executor.audit import redact_pii, write_audit_event

# Per-agent tool allowlists (SPEC.md section 5A)
AGENT_TOOL_ALLOWLIST: dict[str, set[str]] = {
    "Intake": {"read_challan", "lookup_supplier", "lookup_po"},
    "Planner": {"get_task_state", "get_skill_catalog"},
    "Policy": {"check_limits", "check_duplicate", "search_sop", "lookup_supplier", "lookup_po"},
    "Approval": {"request_approval", "send_notification", "schedule_reminder"},
    "Executor": {"run_skill", "computer_use_step", "save_skill"},
    "Verifier": {"capture_screen", "read_erp_receipt", "read_sheet_row", "read_sent_mail"},
    "Closer": {"write_audit", "update_supplier_stats", "notify_worker"},
    "Insights": {"query_audit", "supplier_scorecard"},
}


def authorize_tool_call(
    *,
    agent_name: str,
    tool_name: str,
    tenant_id: str,
    task_id: str,
    store: InMemoryFirestoreStore | None = None,
) -> None:
    """Enforce per-agent tool allowlist and tenant/task presence; audit and raise on denial."""
    if not tenant_id or not task_id:
        raise PermissionError("Both tenant_id and task_id are required for every tool call")

    allowed = AGENT_TOOL_ALLOWLIST.get(agent_name, set())
    if tool_name not in allowed:
        write_audit_event(
            tenant_id=tenant_id,
            task_id=task_id,
            actor="agent",
            event="tool.denied",
            after={"agent": agent_name, "tool": tool_name, "reason": "not in agent allowlist"},
            store=store,
        )
        raise PermissionError(f"Agent '{agent_name}' is not authorised to call tool '{tool_name}'")


def before_model_redact(prompt_text: str) -> str:
    """Redact PII (phone numbers, secrets) before sending text to an LLM."""
    return str(redact_pii(prompt_text))


def record_usage_cost(
    *,
    task_id: str,
    input_tokens: int = 0,
    output_tokens: int = 0,
    audio_minutes: float = 0.0,
    computer_use_calls: int = 0,
    cost_usd: float = 0.0,
    store: InMemoryFirestoreStore | None = None,
) -> dict[str, Any]:
    """Accumulate model token, audio, and computer-use usage into tasks/{id}.cost."""
    target_store = store or get_store()
    doc = target_store.get_doc(Collections.TASKS, task_id) or {"task_id": task_id}
    cost = doc.get(
        "cost",
        {
            "input_tokens": 0,
            "output_tokens": 0,
            "audio_minutes": 0.0,
            "computer_use_calls": 0,
            "cost_usd": 0.0,
        },
    )
    cost["input_tokens"] += input_tokens
    cost["output_tokens"] += output_tokens
    cost["audio_minutes"] = round(cost["audio_minutes"] + audio_minutes, 4)
    cost["computer_use_calls"] += computer_use_calls
    cost["cost_usd"] = round(cost["cost_usd"] + cost_usd, 6)
    doc["cost"] = cost
    target_store.set_doc(Collections.TASKS, task_id, doc)
    return cost
