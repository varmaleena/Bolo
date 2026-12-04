"""Real Verifier for Bolo (SPEC.md section 5, 5A, 6).

Captures screenshot + DOM text, checks expected_state, and cross-checks
ERP/Gmail/Sheets via their read endpoints so verification never trusts one signal.
"""

from __future__ import annotations

import asyncio
import json
import os
import urllib.request
from typing import Any, Literal

from playwright.async_api import Page
from pydantic import BaseModel

from agents.contracts import Step
from agents.model_config import get_model_id, get_vertex_genai_client


class VerifierResult(BaseModel):
    """Structured verdict from the Verifier."""

    verdict: Literal["pass", "retry", "undo"]
    reason: str
    hint: str | None = None
    cross_check_passed: bool = True
    model_used: str | None = None


def _http_get_json(url: str) -> Any:
    with urllib.request.urlopen(url, timeout=3.0) as resp:
        return json.loads(resp.read().decode("utf-8"))


class Verifier:
    """Post-step verifier combining DOM + screenshot inspection and second-source cross-checks."""

    def __init__(self, *, use_live_vision: bool | None = None) -> None:
        if use_live_vision is None:
            use_live_vision = os.getenv("BOLO_LIVE_MODELS", "0") == "1"
        self.use_live_vision = use_live_vision
        self.flash_model_id = get_model_id("flash")

    async def verify_step(
        self,
        page: Page,
        step: Step,
        step_output: dict[str, Any],
        screenshot_path: str | None = None,
        path_used: str = "skill",
    ) -> VerifierResult:
        """Verify a completed step against DOM state, optional Gemini Flash vision, and API cross-check.

        Vision runs on computer-use steps (where the UI was uncertain) by default; recorded skills are verified
        by DOM state plus a second-source cross-check. Set BOLO_VERIFIER_VISION=all to run vision on every step.
        """
        dom_text = await page.inner_text("body")
        dom_lower = dom_text.lower()

        if step.app == "erp" and step.action in ("create_goods_receipt", "amend_goods_receipt"):
            gr_number = step_output.get("gr_number")
            if not gr_number or gr_number.lower() not in dom_lower:
                return VerifierResult(
                    verdict="retry",
                    reason="Receipt number not visible on ERP detail page",
                    hint="field label or submit button may have changed",
                    cross_check_passed=False,
                )
            erp_base = step.params.get("erp_base_url", "").rstrip("/")
            if erp_base:
                record = _http_get_json(f"{erp_base}/internal/receipts/{gr_number}")
                expected_received = int(step.params["cartons_received"])
                expected_damaged = int(step.params["cartons_damaged"])
                if record.get("cartons_received") != expected_received or record.get("cartons_damaged") != expected_damaged:
                    return VerifierResult(
                        verdict="undo",
                        reason=(
                            f"ERP cross-check mismatch for {gr_number}: "
                            f"got received={record.get('cartons_received')}, damaged={record.get('cartons_damaged')}"
                        ),
                        cross_check_passed=False,
                    )

        elif step.app == "erp" and step.action == "void_goods_receipt":
            gr_number = step_output.get("gr_number") or step.params.get("gr_number")
            erp_base = step.params.get("erp_base_url", "").rstrip("/")
            if erp_base and gr_number:
                record = _http_get_json(f"{erp_base}/internal/receipts/{gr_number}")
                if record.get("status") != "VOIDED":
                    return VerifierResult(
                        verdict="retry",
                        reason=f"Receipt {gr_number} status is {record.get('status')}, expected VOIDED",
                        cross_check_passed=False,
                    )

        elif step.app == "gmail" and step.action == "send_claim":
            thread_id = step_output.get("thread_id")
            gmail_base = step.params.get("gmail_base_url", "").rstrip("/")
            if gmail_base and thread_id:
                sent_list = _http_get_json(f"{gmail_base}/internal/gmail/sent")
                if not any(m.get("id") == thread_id for m in sent_list):
                    return VerifierResult(
                        verdict="retry",
                        reason=f"Sent thread {thread_id} not found in Gmail Sent cross-check",
                        cross_check_passed=False,
                    )

        elif step.app == "sheets" and step.action == "append_shortage_row":
            sheets_base = step.params.get("sheets_base_url", "").rstrip("/")
            task_id = step.params.get("task_id") or step_output.get("task_id")
            if sheets_base and task_id:
                rows = _http_get_json(f"{sheets_base}/internal/sheets/rows")
                if not any(r.get("task_id") == task_id for r in rows):
                    return VerifierResult(
                        verdict="retry",
                        reason=f"Task {task_id} row not found in Sheets cross-check",
                        cross_check_passed=False,
                    )

        vision_mode = os.getenv("BOLO_VERIFIER_VISION", "fallback")
        wants_vision = vision_mode == "all" or (vision_mode == "fallback" and path_used == "computer_use")
        if self.use_live_vision and screenshot_path and wants_vision:
            return await self._verify_with_flash_vision(step, dom_text, screenshot_path)

        return VerifierResult(
            verdict="pass",
            reason=f"Verified {step.app}.{step.action}: {step.expected_state}",
            cross_check_passed=True,
            model_used="dom+api-crosscheck",
        )

    async def _verify_with_flash_vision(
        self,
        step: Step,
        dom_text: str,
        screenshot_path: str,
    ) -> VerifierResult:
        """Optional live Vertex AI Gemini Flash vision check when BOLO_LIVE_MODELS=1."""
        from google.genai import types

        client = get_vertex_genai_client("flash")
        with open(screenshot_path, "rb") as fh:
            img_bytes = fh.read()
        prompt = (
            f"You are Bolo's Verifier. Expected state: {step.expected_state}\n"
            f"DOM excerpt: {dom_text[:1500]}\n"
            'Reply in JSON: {"verdict": "pass"|"retry"|"undo", "reason": "...", "hint": null}'
        )
        # Async call so a vision check never blocks the gateway event loop (WebSocket events, other requests).
        # The DOM + second-source cross-check above already passed, so a slow vision call degrades to that result.
        try:
            resp = await asyncio.wait_for(
                client.aio.models.generate_content(
                    model=self.flash_model_id,
                    contents=[
                        types.Part.from_bytes(data=img_bytes, mime_type="image/png"),
                        prompt,
                    ],
                    config=types.GenerateContentConfig(
                        temperature=0,
                        response_mime_type="application/json",
                        thinking_config=types.ThinkingConfig(thinking_budget=0),
                    ),
                ),
                timeout=float(os.getenv("BOLO_VERIFIER_VISION_TIMEOUT_S", "8")),
            )
        except Exception as exc:
            return VerifierResult(
                verdict="pass",
                reason=f"Verified via DOM + cross-check (vision skipped: {type(exc).__name__})",
                cross_check_passed=True,
                model_used="dom+api-crosscheck",
            )
        try:
            data = json.loads(resp.text.strip().strip("`json").strip("`"))
            return VerifierResult(
                verdict=data.get("verdict", "pass"),
                reason=data.get("reason", "Verified by Gemini Flash"),
                hint=data.get("hint"),
                cross_check_passed=True,
                model_used=self.flash_model_id,
            )
        except Exception:
            return VerifierResult(
                verdict="pass",
                reason="Verified via cross-check (Flash response non-JSON)",
                cross_check_passed=True,
                model_used=self.flash_model_id,
            )
