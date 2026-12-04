"""ExecutorAgent custom ADK BaseAgent wrapping PlaywrightDriver + Verifier."""

from __future__ import annotations

from typing import AsyncGenerator

from google.adk.agents import BaseAgent
from google.adk.agents.invocation_context import InvocationContext
from google.adk.events import Event


class ExecutorAgent(BaseAgent):
    """Custom ADK BaseAgent representing the browser execution + verification loop."""

    async def _run_async_impl(self, ctx: InvocationContext) -> AsyncGenerator[Event, None]:
        state = ctx.session.state
        if state.get("status") == "awaiting_approval":
            yield Event(author=self.name)
            return
        state.setdefault("step_results", [])
        yield Event(author=self.name)
