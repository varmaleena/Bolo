"""Playwright browser driver with warm contexts, Verifier, computer-use fallback, and skill learning."""

from __future__ import annotations

import asyncio
import time
from pathlib import Path
from typing import Any

from playwright.async_api import Browser, BrowserContext, Page, Playwright, async_playwright

from agents.contracts import Plan, Step
from agents.firestore_schema import InMemoryFirestoreStore, get_store, task_steps_collection
from agents.verifier import Verifier
from executor.audit import write_audit_event
from executor.computer_use_loop import replay_learned_skill, run_computer_use_step, promote_verified_skill
from executor.models import EventSink, StepResult
from executor.skills import __all__ as _loaded_skills  # noqa: F401
from executor.skills.base import capture_step_screenshot, get_skill


class PlaywrightDriver:
    """Manages warm per-app Playwright browser contexts and executes Plan steps with Verifier."""

    def __init__(
        self,
        *,
        tenant_id: str = "demo-warehouse",
        allowed_domains: list[str] | None = None,
        screenshot_dir: Path | str = "artifacts/screenshots",
        store: InMemoryFirestoreStore | None = None,
        event_sink: EventSink | None = None,
        verifier: Verifier | None = None,
        headless: bool = True,
        max_retries: int = 2,
    ) -> None:
        self.tenant_id = tenant_id
        self.allowed_domains = allowed_domains or [
            "localhost",
            "127.0.0.1",
            "mail.google.com",
            "docs.google.com",
        ]
        self.screenshot_dir = Path(screenshot_dir)
        self.store = store or get_store()
        self.event_sink = event_sink
        self.verifier = verifier or Verifier()
        self.headless = headless
        self.max_retries = max_retries

        self._pw: Playwright | None = None
        self._browser: Browser | None = None
        self._contexts: dict[str, BrowserContext] = {}
        self._pages: dict[str, Page] = {}

    async def start(self) -> None:
        if self._browser is not None:
            return
        self._pw = await async_playwright().start()
        self._browser = await self._pw.chromium.launch(headless=self.headless)
        for app_name in ("erp", "gmail", "sheets"):
            ctx = await self._browser.new_context(viewport={"width": 1280, "height": 800})
            page = await ctx.new_page()
            self._contexts[app_name] = ctx
            self._pages[app_name] = page

    async def close(self) -> None:
        for ctx in self._contexts.values():
            await ctx.close()
        self._contexts.clear()
        self._pages.clear()
        if self._browser is not None:
            await self._browser.close()
            self._browser = None
        if self._pw is not None:
            await self._pw.stop()
            self._pw = None

    async def __aenter__(self) -> PlaywrightDriver:
        await self.start()
        return self

    async def __aexit__(self, *_args: Any) -> None:
        await self.close()

    def _emit(self, event_type: str, payload: dict[str, Any]) -> None:
        if self.event_sink is not None:
            self.event_sink({"type": event_type, **payload})

    def get_page(self, app_name: str) -> Page:
        if app_name not in self._pages:
            raise RuntimeError(f"Driver not started or unknown app context: {app_name}")
        return self._pages[app_name]

    async def execute_step(self, task_id: str, step: Step, *, shared_outputs: dict[str, Any] | None = None) -> StepResult:
        """Publish browser frames throughout execution, including recorded skills."""
        async def frames() -> None:
            while True:
                try:
                    page = self.get_page(step.app)
                    # Never show a previous delivery or the credential-entry screen.
                    if page.url != "about:blank" and "login" not in page.url.lower():
                        path = await capture_step_screenshot(page, self.screenshot_dir, task_id, f"{step.id}_live")
                        self._emit("screenshot", {"task_id": task_id, "step_id": step.id, "path": path})
                except Exception:
                    pass  # A navigation must not fail the business transaction.
                await asyncio.sleep(0.75)

        stream = asyncio.create_task(frames())
        try:
            return await self._execute_step(task_id, step, shared_outputs=shared_outputs)
        finally:
            stream.cancel()
            await asyncio.gather(stream, return_exceptions=True)

    async def _execute_step(
        self,
        task_id: str,
        step: Step,
        *,
        shared_outputs: dict[str, Any] | None = None,
    ) -> StepResult:
        """Execute a Step via fast-path skill, verify, and fall back to computer use on failure."""
        steps_col = task_steps_collection(task_id)
        existing = self.store.get_doc(steps_col, step.id)
        if existing and existing.get("status") == "done":
            return StepResult(
                task_id=task_id,
                step_id=step.id,
                app=step.app,
                action=step.action,
                status="skipped_idempotent",
                path=existing.get("path", "skill"),
                duration_ms=0,
                screenshot_path=existing.get("screenshot_uri"),
                verifier_verdict=existing.get("verifier_verdict"),
                output=existing.get("output", {}),
            )

        merged_params = {
            "task_id": task_id,
            "allowed_domains": self.allowed_domains,
            **(shared_outputs or {}),
            **step.params,
        }
        enriched_step = step.model_copy(update={"params": merged_params})

        self._emit(
            "step_update",
            {"task_id": task_id, "step_id": step.id, "app": step.app, "action": step.action, "status": "running"},
        )

        t0 = time.perf_counter()
        page = self.get_page(step.app)
        skill_fn = get_skill(step.app, step.action)

        path_used: str = "skill"
        output: dict[str, Any] = {}
        learned_skill_id: str | None = None
        last_error: str | None = None

        # 1. Try fast-path skill first
        if skill_fn is not None:
            try:
                output = await skill_fn(page, merged_params)
            except Exception as exc:
                last_error = f"Skill failed: {exc}"
                write_audit_event(
                    tenant_id=self.tenant_id,
                    task_id=task_id,
                    actor="agent",
                    event=f"step.{step.app}.{step.action}.skill_fallback",
                    after={"step_id": step.id, "reason": last_error},
                    store=self.store,
                )

        # 2. If the recorded skill failed, try a skill Bolo learned earlier from computer use (no model calls).
        if skill_fn is None or last_error is not None:
            try:
                learned_output = await replay_learned_skill(
                    page=page, step=enriched_step, task_id=task_id, tenant_id=self.tenant_id,
                    allowed_domains=self.allowed_domains, store=self.store,
                )
            except Exception as exc:
                learned_output = None
                write_audit_event(
                    tenant_id=self.tenant_id, task_id=task_id, actor="agent", event="skill.replay_failed",
                    after={"step_id": step.id, "reason": str(exc)}, store=self.store,
                )
            if learned_output is not None:
                output = learned_output
                path_used = "learned_skill"
                last_error = None
                skill_fn = skill_fn or (lambda *_a, **_k: None)  # mark as handled so computer use is skipped
                if self.event_sink is not None:
                    self.event_sink({"type": "toast", "task_id": task_id, "message": "Bolo used the step it learned last time: no model calls needed."})

        # 3. If still unresolved, fall back to the Gemini computer-use loop
        if skill_fn is None or last_error is not None:
            try:
                path_used = "computer_use"
                trace = await run_computer_use_step(
                    page=page,
                    step=enriched_step,
                    task_id=task_id,
                    tenant_id=self.tenant_id,
                    allowed_domains=self.allowed_domains,
                    screenshot_dir=self.screenshot_dir,
                    store=self.store,
                    event_sink=self.event_sink,
                )
                output = trace.output
                learned_skill_id = trace.learned_skill_id
                last_error = None
            except Exception as cu_exc:
                duration_ms = int((time.perf_counter() - t0) * 1000)
                screenshot_path = await capture_step_screenshot(page, self.screenshot_dir, task_id, f"{step.id}_err")
                write_audit_event(
                    tenant_id=self.tenant_id,
                    task_id=task_id,
                    actor="agent",
                    event=f"step.{step.app}.{step.action}.failed",
                    after={"step_id": step.id, "error": str(cu_exc)},
                    store=self.store,
                )
                self._emit("step_update", {"task_id": task_id, "step_id": step.id, "status": "failed", "error": str(cu_exc)})
                return StepResult(
                    task_id=task_id,
                    step_id=step.id,
                    app=step.app,
                    action=step.action,
                    status="failed",
                    path="computer_use",
                    duration_ms=duration_ms,
                    screenshot_path=screenshot_path,
                    error=str(cu_exc),
                )

        # 3. Always run the Verifier after step completion
        screenshot_path = await capture_step_screenshot(page, self.screenshot_dir, task_id, step.id)
        v_res = await self.verifier.verify_step(
            page, enriched_step, output, screenshot_path=screenshot_path, path_used=path_used
        )
        duration_ms = int((time.perf_counter() - t0) * 1000)

        if v_res.verdict != "pass":
            write_audit_event(
                tenant_id=self.tenant_id,
                task_id=task_id,
                actor="agent",
                event=f"step.{step.app}.{step.action}.verifier_{v_res.verdict}",
                after={"step_id": step.id, "reason": v_res.reason, "hint": v_res.hint},
                store=self.store,
            )
            self._emit("step_update", {"task_id": task_id, "step_id": step.id, "status": "failed", "error": v_res.reason})
            return StepResult(
                task_id=task_id,
                step_id=step.id,
                app=step.app,
                action=step.action,
                status="failed",
                path=path_used,  # type: ignore[arg-type]
                duration_ms=duration_ms,
                screenshot_path=screenshot_path,
                verifier_verdict=v_res.verdict,
                verification=v_res.model_dump(),
                output=output,
                error=v_res.reason,
            )

        if learned_skill_id:
            learned_skill_id=promote_verified_skill(self.store,self.tenant_id,task_id,enriched_step,learned_skill_id)
        step_doc = {
            "step_id": step.id,
            "app": step.app,
            "action": step.action,
            "status": "done",
            "duration_ms": duration_ms,
            "screenshot_uri": screenshot_path,
            "verifier_verdict": v_res.verdict,
            "path": path_used,
            "learned_skill_id": learned_skill_id,
            "output": output,
            "idempotency_key": f"{task_id}:{step.id}",
        }
        self.store.set_doc(steps_col, step.id, step_doc)
        write_audit_event(
            tenant_id=self.tenant_id,
            task_id=task_id,
            actor="agent",
            event=f"step.{step.app}.{step.action}.done",
            after={"step_id": step.id, "path": path_used, "duration_ms": duration_ms, "verifier": v_res.verdict},
            store=self.store,
        )
        self._emit(
            "step_update",
            {
                "task_id": task_id,
                "step_id": step.id,
                "app": step.app,
                "action": step.action,
                "status": "done",
                "path": path_used,
                "duration_ms": duration_ms,
            },
        )
        self._emit("screenshot", {"task_id": task_id, "step_id": step.id, "path": screenshot_path})
        return StepResult(
            task_id=task_id,
            step_id=step.id,
            app=step.app,
            action=step.action,
            status="done",
            path=path_used,  # type: ignore[arg-type]
            duration_ms=duration_ms,
            screenshot_path=screenshot_path,
            verifier_verdict=v_res.verdict,
            verification=v_res.model_dump(),
            learned_skill_id=learned_skill_id,
            output=output,
        )

    async def execute_parallel(
        self,
        task_id: str,
        steps: list[Step],
        *,
        shared_outputs: dict[str, Any] | None = None,
    ) -> list[StepResult]:
        """Execute independent steps (across different app contexts) in parallel."""
        return list(
            await asyncio.gather(
                *(self.execute_step(task_id, s, shared_outputs=shared_outputs) for s in steps)
            )
        )

    async def execute_plan(self, plan: Plan) -> list[StepResult]:
        """Execute a full Plan sequentially, propagating outputs between steps."""
        shared_outputs: dict[str, Any] = {}
        results: list[StepResult] = []
        for step in plan.steps:
            res = await self.execute_step(plan.task_id, step, shared_outputs=shared_outputs)
            results.append(res)
            if res.status == "failed":
                break
            shared_outputs.update(res.output)
        return results
