"""Planner ADK LlmAgent and deterministic plan builder/patcher (SPEC.md sections 5 & 5A)."""

from __future__ import annotations

from typing import Any

from google.adk.agents import LlmAgent
from google.adk.tools import FunctionTool

from agents.callbacks import authorize_tool_call
from agents.contracts import Plan, Step, TaskEntities
from agents.firestore_schema import Collections, InMemoryFirestoreStore, get_store
from agents.runtime import demo_data_allowed
from agents.model_config import get_model_id
from executor.audit import write_audit_event
from mcp.data_server import get_task_state


def get_skill_catalog(tenant_id: str, task_id: str) -> list[str]:
    """Return available fast-path skill names for Planner."""
    authorize_tool_call(agent_name="Planner", tool_name="get_skill_catalog", tenant_id=tenant_id, task_id=task_id)
    return [
        "erp.create_goods_receipt",
        "erp.attach_photo",
        "erp.amend_goods_receipt",
        "erp.void_goods_receipt",
        "gmail.draft_claim",
        "gmail.send_claim",
        "sheets.append_shortage_row",
    ]


def build_planner_agent() -> LlmAgent:
    """Construct the ADK Planner LlmAgent."""
    return LlmAgent(
        name="Planner",
        model=get_model_id("planner"),
        instruction=(
            "You are Bolo's Planner. Convert validated TaskEntities into an ordered Plan "
            "across erp, gmail, and sheets. Never execute steps yourself."
        ),
        tools=[
            FunctionTool(get_task_state),
            FunctionTool(get_skill_catalog),
        ],
    )


def build_plan(
    *,
    task_id: str,
    entities: TaskEntities,
    unit_price: float,
    erp_base_url: str = "http://127.0.0.1:3001",
    workspace_base_url: str = "http://127.0.0.1:3012",
    attachment_path: str | None = None,
    supplier_email: str = "claims@sharmatraders.example",
    version: int = 1,
) -> Plan:
    """Build the ordered hero-flow Plan from TaskEntities."""
    if not demo_data_allowed():
        raise RuntimeError("Legacy browser-demo orchestration is disabled. Use the real Bolo ERP workflow.")
    claim_inr = round(entities.cartons_damaged * unit_price, 2)
    po_ref = entities.po_ref or "PO-2026-001"
    attachment_name = attachment_path.split("/")[-1].split("\\")[-1] if attachment_path else "damage_photo.jpg"

    steps = [
        Step(
            id="step-1",
            app="erp",
            action="create_goods_receipt",
            params={
                "erp_base_url": erp_base_url,
                "supplier": entities.supplier,
                "po_ref": po_ref,
                "cartons_received": entities.cartons_received,
                "cartons_damaged": entities.cartons_damaged,
                "attachment_path": attachment_path,
                "remarks": f"Received {entities.cartons_received}, damaged {entities.cartons_damaged}",
            },
            expected_state=(
                f"Goods receipt shows Supplier {entities.supplier}, "
                f"Received {entities.cartons_received}, Damaged {entities.cartons_damaged}"
            ),
            compensation="void_goods_receipt",
        ),
        Step(
            id="step-2",
            app="erp",
            action="attach_photo",
            params={
                "erp_base_url": erp_base_url,
                "attachment_name": attachment_name,
            },
            expected_state=f"Damage photo {attachment_name} attached to goods receipt",
            compensation=None,
        ),
        Step(
            id="step-3",
            app="gmail",
            action="draft_claim",
            params={
                "gmail_base_url": workspace_base_url,
                "to_email": supplier_email,
                "subject": f"Damage Claim - {po_ref} ({entities.cartons_damaged} Cartons)",
                "body": (
                    f"Dear {entities.supplier}, {entities.cartons_damaged} of {entities.cartons_received} "
                    f"cartons arrived damaged on {po_ref}. Claim amount: INR {claim_inr:.2f}."
                ),
                "attachment_name": attachment_name,
            },
            expected_state="Claim email draft saved in Gmail",
            compensation="delete_gmail_draft",
        ),
        Step(
            id="step-4",
            app="gmail",
            action="send_claim",
            params={"gmail_base_url": workspace_base_url},
            expected_state="Claim email sent to supplier",
            compensation="send_claim_withdrawn",
        ),
        Step(
            id="step-5",
            app="sheets",
            action="append_shortage_row",
            params={
                "sheets_base_url": workspace_base_url,
                "supplier": entities.supplier,
                "po_ref": po_ref,
                "cartons_received": entities.cartons_received,
                "cartons_damaged": entities.cartons_damaged,
                "claim_inr": claim_inr,
                "approval_status": "approved",
                "approver": "Priya",
            },
            expected_state=f"Shortage row for {task_id} appended to Shortages & Claims",
            compensation="mark_sheet_row_cancelled",
        ),
    ]
    return Plan(task_id=task_id, steps=steps, version=version)


def apply_correction(
    *,
    tenant_id: str,
    plan: Plan,
    entities: TaskEntities,
    field: str,
    new_value: Any,
    heard_as: str,
    unit_price: float,
    already_submitted_gr: str | None = None,
    store: InMemoryFirestoreStore | None = None,
) -> tuple[Plan, TaskEntities]:
    """Patch TaskEntities & Plan on a spoken/text correction; increments Plan.version."""
    target_store = store or get_store()
    old_value = getattr(entities, field)
    updated_entities = entities.model_copy(update={field: new_value})
    new_claim = round(updated_entities.cartons_damaged * unit_price, 2)

    new_steps: list[Step] = []
    for step in plan.steps:
        params = dict(step.params)
        if step.app == "erp" and step.action == "create_goods_receipt":
            if already_submitted_gr:
                new_steps.append(
                    Step(
                        id=f"{step.id}-amend-v{plan.version + 1}",
                        app="erp",
                        action="amend_goods_receipt",
                        params={
                            "erp_base_url": params["erp_base_url"],
                            "gr_number": already_submitted_gr,
                            "cartons_received": updated_entities.cartons_received,
                            "cartons_damaged": updated_entities.cartons_damaged,
                            "remarks": f"Amended via correction ({field}: {old_value}->{new_value})",
                        },
                        expected_state=(
                            f"Goods receipt {already_submitted_gr} amended to "
                            f"Received {updated_entities.cartons_received}, Damaged {updated_entities.cartons_damaged}"
                        ),
                        compensation="void_goods_receipt",
                    )
                )
                continue
            params["cartons_received"] = updated_entities.cartons_received
            params["cartons_damaged"] = updated_entities.cartons_damaged
            params["supplier"] = updated_entities.supplier
        elif step.app == "gmail" and step.action == "draft_claim":
            params["body"] = (
                f"Dear {updated_entities.supplier}, {updated_entities.cartons_damaged} of "
                f"{updated_entities.cartons_received} cartons arrived damaged. Claim amount: INR {new_claim:.2f}."
            )
        elif step.app == "sheets" and step.action == "append_shortage_row":
            params["cartons_received"] = updated_entities.cartons_received
            params["cartons_damaged"] = updated_entities.cartons_damaged
            params["claim_inr"] = new_claim
            params["supplier"] = updated_entities.supplier

        new_steps.append(step.model_copy(update={"params": params}))

    updated_plan = Plan(task_id=plan.task_id, steps=new_steps, version=plan.version + 1)

    write_audit_event(
        tenant_id=tenant_id,
        task_id=plan.task_id,
        actor="worker",
        event="task.correction",
        before={field: old_value, "plan_version": plan.version},
        after={field: new_value, "heard_as": heard_as, "plan_version": updated_plan.version},
        store=target_store,
    )
    existing_task = target_store.get_doc(Collections.TASKS, plan.task_id) or {"task_id": plan.task_id}
    existing_task.update(
        {
            "entities": updated_entities.model_dump(),
            "plan_version": updated_plan.version,
            "claim_inr": new_claim,
        }
    )
    target_store.set_doc(Collections.TASKS, plan.task_id, existing_task)
    return updated_plan, updated_entities
