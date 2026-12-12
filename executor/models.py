"""Data models for the Bolo Executor."""

from __future__ import annotations

from typing import Any, Callable, Literal
from pydantic import BaseModel, Field


class StepResult(BaseModel):
    """Result of executing a single Plan Step."""

    task_id: str
    step_id: str
    app: Literal["erp", "gmail", "sheets"]
    action: str
    status: Literal["done", "failed", "skipped_idempotent"]
    path: Literal["skill", "learned_skill", "computer_use"] = "skill"
    duration_ms: int = 0
    screenshot_path: str | None = None
    verifier_verdict: Literal["pass", "retry", "undo"] | None = None
    verification: dict[str, Any] = Field(default_factory=dict)
    learned_skill_id: str | None = None
    output: dict[str, Any] = Field(default_factory=dict)
    error: str | None = None


EventSink = Callable[[dict[str, Any]], None]
