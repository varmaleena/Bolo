"""OpenTelemetry tracing plugin for Bolo (one trace per task, one span per step/agent)."""

from __future__ import annotations

import time
from contextlib import contextmanager
from typing import Any, Iterator

from opentelemetry import trace

_TRACER = trace.get_tracer("bolo.agents")


@contextmanager
def trace_span(name: str, *, task_id: str, attributes: dict[str, Any] | None = None) -> Iterator[dict[str, Any]]:
    """Open an OpenTelemetry span and return timing metadata for task_id."""
    meta: dict[str, Any] = {"name": name, "task_id": task_id, "duration_ms": 0}
    t0 = time.perf_counter()
    with _TRACER.start_as_current_span(name) as span:
        span.set_attribute("bolo.task_id", task_id)
        for k, v in (attributes or {}).items():
            span.set_attribute(f"bolo.{k}", str(v))
        try:
            yield meta
        finally:
            meta["duration_ms"] = int((time.perf_counter() - t0) * 1000)
            span.set_attribute("bolo.duration_ms", meta["duration_ms"])
