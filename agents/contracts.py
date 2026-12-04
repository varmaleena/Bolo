"""Pydantic contracts for Bolo agents (SPEC.md section 5)."""

from typing import Any, Literal
from pydantic import BaseModel, Field


class TaskEntities(BaseModel):
    """Extracted and validated entities for a warehouse receiving task."""

    supplier: str
    supplier_id: str | None = None
    cartons_received: int
    cartons_damaged: int
    po_ref: str | None = None
    language: str
    confidence: dict[str, float] = Field(default_factory=dict)


class Step(BaseModel):
    """A single executable step in a Bolo workflow plan."""

    id: str
    app: Literal["erp", "gmail", "sheets"]
    action: str  # e.g. create_goods_receipt
    params: dict[str, Any] = Field(default_factory=dict)
    expected_state: str  # natural-language assertion for verifier
    compensation: str | None = None  # how to undo


class Plan(BaseModel):
    """Ordered execution plan for a task; version increments on each correction."""

    task_id: str
    steps: list[Step]
    version: int = 1


class PolicyDecision(BaseModel):
    """Outcome of code-enforced policy checks and SOP evaluation."""

    verdict: Literal["ok", "needs_approval", "block"]
    reasons: list[str] = Field(default_factory=list)
    claim_value_inr: float | None = None
