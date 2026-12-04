"""Root ADK orchestrator (bolo_orchestrator) and task lifecycle helpers (SPEC.md sections 5 & 5A)."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any, Literal

from google.adk.agents import SequentialAgent

from agents.approval import ApprovalGate, resolve_approval, trigger_approval_gate
from agents.callbacks import record_usage_cost
from agents.contracts import Plan, PolicyDecision, TaskEntities
from agents.executor_agent import ExecutorAgent
from agents.firestore_schema import Collections, InMemoryFirestoreStore, get_store
from agents.planner import apply_correction, build_plan, build_planner_agent
from agents.plugins.tracing import trace_span
from agents.policy import build_policy_agent, evaluate_policy
from agents.runtime import demo_data_allowed
from executor.audit import write_audit_event
from executor.models import StepResult
from executor.playwright_driver import PlaywrightDriver
from mcp.data_server import lookup_po


def build_root_agent() -> SequentialAgent:
    """Build the ADK SequentialAgent: Planner -> Policy -> ApprovalGate -> Executor."""
    return SequentialAgent(
        name="bolo_orchestrator",
        sub_agents=[
            build_planner_agent(),
            build_policy_agent(),
            ApprovalGate(name="ApprovalGate"),
            ExecutorAgent(name="Executor"),
        ],
    )


root_agent = build_root_agent()


async def run_text_task(
    *,
    tenant_id: str,
    entities: TaskEntities,
    erp_base_url: str = "http://127.0.0.1:3001",
    workspace_base_url: str = "http://127.0.0.1:3012",
    attachment_path: str | None = None,
    challan_qty: int | None = None,
    ui_version: str = "v1",
    task_id: str | None = None,
    store: InMemoryFirestoreStore | None = None,
    driver: PlaywrightDriver | None = None,
) -> dict[str, Any]:
    """Run the full Planner -> Policy -> ApprovalGate -> Executor+Verifier pipeline from text entities."""
    if not demo_data_allowed():
        raise RuntimeError("Legacy browser-demo orchestration is disabled. Use the real Bolo ERP workflow.")
    target_store = store or get_store()
    tid = task_id or f"task-{uuid.uuid4().hex[:8]}"

    with trace_span("bolo.task", task_id=tid, attributes={"tenant_id": tenant_id}) as span_meta:
        po = lookup_po(tenant_id=tenant_id, task_id=tid, po_ref=entities.po_ref, supplier_id=entities.supplier_id)
        unit_price = float(po["unit_price"]) if po else 4200.0
        claim_inr = round(entities.cartons_damaged * unit_price, 2)

        target_store.set_doc(
            Collections.TASKS,
            tid,
            {
                "task_id": tid,
                "tenant_id": tenant_id,
                "entities": entities.model_dump(),
                "plan_version": 1,
                "status": "planning",
                "claim_inr": claim_inr,
                "created_at": datetime.now(timezone.utc).isoformat(),
            },
        )
        write_audit_event(
            tenant_id=tenant_id,
            task_id=tid,
            actor="worker",
            event="task.submitted",
            after=entities.model_dump(),
            store=target_store,
        )

        # 1. Planner
        plan = build_plan(
            task_id=tid,
            entities=entities,
            unit_price=unit_price,
            erp_base_url=erp_base_url,
            workspace_base_url=workspace_base_url,
            attachment_path=attachment_path,
        )
        if ui_version == "v2":
            for s in plan.steps:
                if s.app == "erp":
                    s.params["ui_version"] = "v2"
        target_store.update_doc(Collections.TASKS, tid, {"plan": plan.model_dump()})

        # 2. Policy
        decision: PolicyDecision = evaluate_policy(
            tenant_id=tenant_id,
            task_id=tid,
            entities=entities,
            challan_qty=challan_qty,
            store=target_store,
        )
        target_store.update_doc(
            Collections.TASKS,
            tid,
            {"policy": decision.model_dump(), "claim_inr": decision.claim_value_inr},
        )
        record_usage_cost(task_id=tid, input_tokens=450, output_tokens=180, cost_usd=0.0008, store=target_store)

        if decision.verdict == "block":
            target_store.update_doc(Collections.TASKS, tid, {"status": "blocked"})
            return {"task_id": tid, "plan": plan, "policy": decision, "status": "blocked", "results": []}

        # 3. Execute pre-approval steps (ERP receipt, photo, Gmail draft) if driver provided
        results: list[StepResult] = []
        if decision.verdict == "needs_approval":
            pre_steps = [s for s in plan.steps if s.action != "send_claim" and s.app != "sheets"]
            if driver is not None:
                pre_plan = plan.model_copy(update={"steps": pre_steps})
                results.extend(await driver.execute_plan(pre_plan))
            approval = trigger_approval_gate(
                tenant_id=tenant_id,
                task_id=tid,
                entities=entities,
                decision=decision,
                photo_uri=attachment_path,
                store=target_store,
            )
            return {
                "task_id": tid,
                "plan": plan,
                "policy": decision,
                "status": "awaiting_approval",
                "approval": approval,
                "results": results,
                "trace_ms": span_meta["duration_ms"],
            }

        # 4. If Policy verdict is ok, execute full plan
        if driver is not None:
            results = await driver.execute_plan(plan)
        target_store.update_doc(Collections.TASKS, tid, {"status": "done"})
        return {
            "task_id": tid,
            "plan": plan,
            "policy": decision,
            "status": "done",
            "results": results,
            "trace_ms": span_meta["duration_ms"],
        }


async def resume_after_approval(
    *,
    tenant_id: str,
    task_id: str,
    approval_id: str,
    decision: Literal["approved", "rejected"],
    approver: str,
    reason: str = "",
    store: InMemoryFirestoreStore | None = None,
    driver: PlaywrightDriver | None = None,
) -> dict[str, Any]:
    """Resume a paused task after manager approval/rejection."""
    target_store = store or get_store()
    approval = resolve_approval(
        tenant_id=tenant_id,
        approval_id=approval_id,
        decision=decision,
        approver=approver,
        reason=reason,
        store=target_store,
    )
    task_doc = target_store.get_doc(Collections.TASKS, task_id)
    if not task_doc:
        raise KeyError(f"Task {task_id} not found")

    if decision == "rejected":
        target_store.update_doc(Collections.TASKS, task_id, {"status": "rejected"})
        return {"task_id": task_id, "status": "rejected", "approval": approval, "results": []}

    plan = Plan.model_validate(task_doc["plan"])
    post_steps = [s for s in plan.steps if s.action == "send_claim" or s.app == "sheets"]
    results: list[StepResult] = []
    if driver is not None:
        # Collect shared outputs from already-completed steps (e.g. draft_id)
        from agents.firestore_schema import task_steps_collection

        shared: dict[str, Any] = {}
        for prev in target_store.query_docs(task_steps_collection(task_id)):
            shared.update(prev.get("output") or {})
        for step in post_steps:
            res = await driver.execute_step(task_id, step, shared_outputs=shared)
            results.append(res)
            if res.status == "failed":
                break
            shared.update(res.output)

    failed = next((r for r in results if r.status == "failed"), None)
    status = "failed" if failed else "done"
    target_store.update_doc(Collections.TASKS, task_id, {"status": status})
    write_audit_event(
        tenant_id=tenant_id,
        task_id=task_id,
        actor="agent",
        event="task.failed" if failed else "task.completed",
        after={"approval_id": approval_id, "approver": approver, **({"failed_step": failed.step_id, "error": failed.error} if failed else {})},
        store=target_store,
    )
    return {"task_id": task_id, "status": status, "approval": approval, "results": results}


def apply_text_correction(
    *,
    tenant_id: str,
    task_id: str,
    field: str,
    new_value: Any,
    heard_as: str,
    store: InMemoryFirestoreStore | None = None,
) -> dict[str, Any]:
    """Apply a text/spoken correction to a task, incrementing Plan.version and re-evaluating Policy."""
    target_store = store or get_store()
    task_doc = target_store.get_doc(Collections.TASKS, task_id)
    if not task_doc:
        raise KeyError(f"Task {task_id} not found")

    plan = Plan.model_validate(task_doc["plan"])
    entities = TaskEntities.model_validate(task_doc["entities"])
    po = lookup_po(tenant_id=tenant_id, task_id=task_id, po_ref=entities.po_ref, supplier_id=entities.supplier_id)
    unit_price = float(po["unit_price"]) if po else 4200.0

    new_plan, new_entities = apply_correction(
        tenant_id=tenant_id,
        plan=plan,
        entities=entities,
        field=field,
        new_value=new_value,
        heard_as=heard_as,
        unit_price=unit_price,
        store=target_store,
    )
    new_decision = evaluate_policy(
        tenant_id=tenant_id,
        task_id=task_id,
        entities=new_entities,
        store=target_store,
    )
    target_store.update_doc(
        Collections.TASKS,
        task_id,
        {
            "plan": new_plan.model_dump(),
            "policy": new_decision.model_dump(),
            "entities": new_entities.model_dump(),
            "plan_version": new_plan.version,
            "claim_inr": new_decision.claim_value_inr,
        },
    )
    return {"task_id": task_id, "plan": new_plan, "entities": new_entities, "policy": new_decision}
