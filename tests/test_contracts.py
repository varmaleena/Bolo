"""Unit tests for Bolo Pydantic contracts (SPEC.md section 5)."""

import pytest
from pydantic import ValidationError

from agents.contracts import Plan, PolicyDecision, Step, TaskEntities


def test_task_entities_valid():
    entities = TaskEntities(
        supplier="Sharma Traders",
        supplier_id="sup-001",
        cartons_received=28,
        cartons_damaged=3,
        po_ref="PO-2026-001",
        language="hi-Latn",
        confidence={"supplier": 0.94, "cartons_received": 0.98, "cartons_damaged": 0.95},
    )
    assert entities.supplier == "Sharma Traders"
    assert entities.cartons_received == 28
    assert entities.cartons_damaged == 3


def test_task_entities_optional_fields():
    entities = TaskEntities(
        supplier="Sharma Traders",
        cartons_received=10,
        cartons_damaged=0,
        language="en-IN",
    )
    assert entities.supplier_id is None
    assert entities.po_ref is None
    assert entities.confidence == {}


def test_step_and_plan_valid():
    step = Step(
        id="step-1",
        app="erp",
        action="create_goods_receipt",
        params={"supplier": "Sharma Traders", "cartons_received": 28, "cartons_damaged": 3},
        expected_state="Goods receipt GR-1042 shows Supplier Sharma Traders, Received 28, Damaged 3",
        compensation="void_goods_receipt",
    )
    plan = Plan(task_id="task-123", steps=[step], version=1)
    assert plan.version == 1
    assert plan.steps[0].app == "erp"


def test_step_invalid_app_rejected():
    with pytest.raises(ValidationError):
        Step(
            id="step-1",
            app="slack",
            action="post_message",
            params={},
            expected_state="posted",
        )


def test_policy_decision_valid_and_invalid():
    decision = PolicyDecision(
        verdict="needs_approval",
        reasons=["SOP-7: claims above ₹10,000 need manager approval"],
        claim_value_inr=12600.0,
    )
    assert decision.verdict == "needs_approval"
    assert decision.claim_value_inr == 12600.0

    with pytest.raises(ValidationError):
        PolicyDecision(verdict="allow", reasons=[])
