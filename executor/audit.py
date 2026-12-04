"""Audit logging and PII redaction helpers for Bolo."""

from __future__ import annotations

import re
import uuid
from datetime import datetime, timezone
from typing import Any

from agents.firestore_schema import Collections, InMemoryFirestoreStore, get_store

_PHONE_RE = re.compile(r"(?<!\d)(?:\+91[\s-]?)?[6-9]\d{9}(?!\d)")
_SECRET_KEYS = {"password", "passwd", "secret", "token", "api_key", "refresh_token"}


def redact_pii(value: Any) -> Any:
    """Redact phone numbers and secret fields before logging or persisting audit events."""
    if isinstance(value, str):
        return _PHONE_RE.sub("[REDACTED_PHONE]", value)
    if isinstance(value, dict):
        cleaned: dict[str, Any] = {}
        for k, v in value.items():
            if str(k).lower() in _SECRET_KEYS:
                cleaned[k] = "[REDACTED_SECRET]"
            else:
                cleaned[k] = redact_pii(v)
        return cleaned
    if isinstance(value, list):
        return [redact_pii(item) for item in value]
    return value


def write_audit_event(
    *,
    tenant_id: str,
    task_id: str,
    actor: str,
    event: str,
    before: Any = None,
    after: Any = None,
    trace_id: str | None = None,
    store: InMemoryFirestoreStore | None = None,
) -> dict[str, Any]:
    """Persist an audit event with tenant_id, task_id, and redacted payloads."""
    target_store = store or get_store()
    event_id = f"aud-{uuid.uuid4().hex[:12]}"
    doc = {
        "id": event_id,
        "tenant_id": tenant_id,
        "task_id": task_id,
        "actor": actor,
        "event": event,
        "before": redact_pii(before),
        "after": redact_pii(after),
        "ts": datetime.now(timezone.utc).isoformat(),
        "trace_id": trace_id or task_id,
    }
    target_store.set_doc(Collections.AUDIT, event_id, doc)
    return doc
