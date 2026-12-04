"""Fast-path Playwright skill: sheets.append_shortage_row."""

from __future__ import annotations

from datetime import date
from typing import Any

from playwright.async_api import Page

from executor.skills.base import assert_allowed_domain, register_skill


@register_skill("sheets", "append_shortage_row")
async def sheets_append_shortage_row(page: Page, params: dict[str, Any]) -> dict[str, Any]:
    """Append a shortage & claim row to the Google Sheets UI."""
    sheets_url = params["sheets_base_url"]
    allowed = params.get("allowed_domains", ["localhost", "127.0.0.1", "docs.google.com"])
    target_url = f"{sheets_url.rstrip('/')}/sheets"
    assert_allowed_domain(target_url, allowed)

    await page.goto(target_url, wait_until="domcontentloaded")
    await page.fill("#sheet-date", str(params.get("date") or date.today().isoformat()))
    await page.fill("#sheet-task-id", str(params["task_id"]))
    await page.fill("#sheet-supplier", str(params["supplier"]))
    await page.fill("#sheet-po", str(params["po_ref"]))
    await page.fill("#sheet-received", str(params["cartons_received"]))
    await page.fill("#sheet-damaged", str(params["cartons_damaged"]))
    await page.fill("#sheet-claim", str(params["claim_inr"]))
    await page.fill("#sheet-approval", str(params.get("approval_status", "approved")))
    await page.fill("#sheet-approver", str(params.get("approver", "Priya")))
    await page.fill("#sheet-thread", str(params.get("email_thread_link", "")))
    await page.click("#append-row-btn")
    await page.wait_for_load_state("domcontentloaded")

    row_count = await page.locator("#shortages-table tbody tr").count()
    return {"row_count": row_count, "sheets_url": page.url}
