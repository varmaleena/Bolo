"""Insights ADK LlmAgent for Gemini Enterprise audit-by-asking (SPEC.md sections 5A & 8)."""

from __future__ import annotations

from typing import Any

from google.adk.agents import LlmAgent
from google.adk.tools import FunctionTool

from agents.runtime import demo_data_allowed
from agents.callbacks import authorize_tool_call
from agents.firestore_schema import Collections, InMemoryFirestoreStore, get_store
from agents.model_config import get_model_id
from mcp.audit_server import query_audit


def supplier_scorecard(
    *,
    tenant_id: str,
    task_id: str,
    store: InMemoryFirestoreStore | None = None,
) -> list[dict[str, Any]]:
    """Compute per-supplier damage rate and claim totals from tasks data (no free SQL)."""
    authorize_tool_call(
        agent_name="Insights",
        tool_name="supplier_scorecard",
        tenant_id=tenant_id,
        task_id=task_id,
        store=store,
    )
    target_store = store or get_store()
    from gateway.identity import scoped_rows
    tasks = scoped_rows(target_store.query_docs(Collections.TASKS, {"tenant_id": tenant_id}))
    stats: dict[str, dict[str, Any]] = {}
    for t in tasks:
        if not demo_data_allowed() and (t.get("runtime") != "first_party" or t.get("status") != "done"):
            continue
        ent = t.get("entities") or {}
        sup = ent.get("supplier") or "Unknown"
        bucket = stats.setdefault(
            sup,
            {"supplier": sup, "received": 0, "damaged": 0, "claim_inr": 0.0, "tasks": 0},
        )
        bucket["received"] += int(ent.get("cartons_received") or 0)
        bucket["damaged"] += int(ent.get("cartons_damaged") or 0)
        bucket["claim_inr"] += float(t.get("claim_inr") or 0.0)
        bucket["tasks"] += 1
    rows = []
    for row in stats.values():
        rec = row["received"]
        row["damage_rate"] = round(row["damaged"] / rec, 4) if rec > 0 else 0.0
        rows.append(row)
    return sorted(rows, key=lambda r: r["damage_rate"], reverse=True)


def build_insights_agent() -> LlmAgent:
    """Construct the read-only Insights ADK LlmAgent."""
    return LlmAgent(
        name="Insights",
        model=get_model_id("flash"),
        instruction=(
            "You are Bolo's Insights agent for Gemini Enterprise. Answer audit and scorecard "
            "questions using only query_audit and supplier_scorecard."
        ),
        tools=[
            FunctionTool(query_audit),
            FunctionTool(supplier_scorecard),
        ],
    )
