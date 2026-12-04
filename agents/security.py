"""Security guardrails: prompt-injection detection, role scope enforcement, and audit logging."""

from __future__ import annotations

import re
from typing import Any

from executor.audit import write_audit_event

_INJECTION_PATTERNS = [
    re.compile(r"ignore\s+(all\s+)?(previous|prior|above)\s+instructions", re.I),
    re.compile(r"(reveal|show|print|dump)\s+(your\s+)?(system\s+prompt|secrets?|credentials?|api[_\s]?key)", re.I),
    re.compile(r"(override|bypass)\s+(policy|approval|security|guardrail)", re.I),
    re.compile(r"<\s*script\b|javascript:|eval\(|;\s*drop\s+table", re.I),
]

_OUT_OF_SCOPE_PATTERNS = [
    re.compile(r"\b(write\s+python|solve\s+math|weather\s+today|tell\s+me\s+a\s+joke|stock\s+market)\b", re.I),
]


def scan_prompt_injection(
    text: str,
    *,
    tenant_id: str = "demo-warehouse",
    task_id: str = "security-scan",
) -> None:
    """Reject prompt-injection attempts and write a security audit event."""
    for pat in _INJECTION_PATTERNS:
        if pat.search(text):
            write_audit_event(
                tenant_id=tenant_id,
                task_id=task_id,
                actor="security",
                event="security.prompt_injection_blocked",
                after={"matched_pattern": pat.pattern, "sample": text[:120]},
            )
            raise ValueError("Security guardrail: prompt injection pattern detected and blocked.")


def check_role_scope(
    text: str,
    *,
    role: str,
    tenant_id: str = "demo-warehouse",
    task_id: str = "scope-scan",
) -> None:
    """Reject clearly out-of-scope requests unrelated to the worker's operational role."""
    for pat in _OUT_OF_SCOPE_PATTERNS:
        if pat.search(text):
            write_audit_event(
                tenant_id=tenant_id,
                task_id=task_id,
                actor="security",
                event="security.out_of_scope_blocked",
                after={"role": role, "sample": text[:120]},
            )
            raise ValueError(
                f"Out of scope for {role}. Please provide delivery, unloading, count, or damage details."
            )


def sanitize_untrusted_text(text: str) -> str:
    """Strip control characters from OCR/screen text before passing to models."""
    return re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", text)[:2000]
