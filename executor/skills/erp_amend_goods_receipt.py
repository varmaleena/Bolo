"""Fast-path Playwright skill: erp.amend_goods_receipt (correction flow)."""

from __future__ import annotations

from typing import Any

from playwright.async_api import Page

from executor.skills.base import assert_allowed_domain, register_skill


@register_skill("erp", "amend_goods_receipt")
async def erp_amend_goods_receipt(page: Page, params: dict[str, Any]) -> dict[str, Any]:
    """Amend an existing goods receipt on LegacyERP."""
    base_url = params["erp_base_url"]
    allowed = params.get("allowed_domains", ["localhost", "127.0.0.1"])
    gr_number = params["gr_number"]
    url = f"{base_url.rstrip('/')}/goods-receipt/{gr_number}"
    assert_allowed_domain(url, allowed)

    await page.goto(url, wait_until="domcontentloaded")
    await page.fill("#amend_received", str(params["cartons_received"]))
    await page.fill("#amend_damaged", str(params["cartons_damaged"]))
    if "remarks" in params:
        await page.fill("#amend_remarks", str(params["remarks"]))
    await page.click("#amend-submit-btn")
    await page.wait_for_load_state("domcontentloaded")

    status = (await page.locator("#receipt-status").inner_text()).strip()
    return {"gr_number": gr_number, "status": status}
