"""Fast-path Playwright skill: erp.create_goods_receipt (ui=v1)."""

from __future__ import annotations

import os
from typing import Any

from playwright.async_api import Page

from executor.skills.base import assert_allowed_domain, register_skill


async def ensure_erp_logged_in(
    page: Page,
    base_url: str,
    allowed_domains: list[str],
    ui_version: str = "v1",
) -> None:
    """Navigate to /goods-receipt and inject credentials only if redirected to /login."""
    assert_allowed_domain(base_url, allowed_domains)
    suffix = "?ui=v2" if ui_version == "v2" else ""
    target = f"{base_url.rstrip('/')}/goods-receipt{suffix}"
    await page.goto(target, wait_until="domcontentloaded")
    if "/login" in page.url:
        user = os.getenv("ERP_DEMO_USER", "supervisor")
        passwd = os.getenv("ERP_DEMO_PASS", "bolo-erp-demo")
        await page.fill("#username", user)
        await page.fill("#password", passwd)
        await page.click("#login-submit")
        await page.wait_for_url("**/goods-receipt**")


@register_skill("erp", "create_goods_receipt")
async def erp_create_goods_receipt(page: Page, params: dict[str, Any]) -> dict[str, Any]:
    """Create a goods receipt on LegacyERP (ui=v1)."""
    base_url = params["erp_base_url"]
    allowed = params.get("allowed_domains", ["localhost", "127.0.0.1"])
    ui_version = params.get("ui_version", "v1")
    await ensure_erp_logged_in(page, base_url, allowed, ui_version=ui_version)

    await page.fill("#supplier", str(params["supplier"]))
    await page.select_option("#po_ref", str(params["po_ref"]))
    await page.fill("#cartons_received", str(params["cartons_received"]), timeout=2500)
    await page.fill("#cartons_damaged", str(params["cartons_damaged"]), timeout=2500)

    attachment_path = params.get("attachment_path")
    if attachment_path:
        await page.set_input_files("#attachment", str(attachment_path))

    if params.get("remarks"):
        await page.fill("#remarks", str(params["remarks"]))

    await page.click("#submit-gr-btn")
    await page.wait_for_url("**/goods-receipt/GR-*")

    gr_number = (await page.locator("#detail-gr-number").inner_text()).strip()
    status = (await page.locator("#receipt-status").inner_text()).strip()
    return {
        "gr_number": gr_number,
        "status": status,
        "receipt_url": page.url,
    }
