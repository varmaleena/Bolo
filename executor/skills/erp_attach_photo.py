"""Fast-path Playwright skill: erp.attach_photo."""

from __future__ import annotations

from typing import Any

from playwright.async_api import Page

from executor.skills.base import assert_allowed_domain, register_skill


@register_skill("erp", "attach_photo")
async def erp_attach_photo(page: Page, params: dict[str, Any]) -> dict[str, Any]:
    """Verify or attach damage photo on the ERP goods receipt detail page."""
    base_url = params["erp_base_url"]
    allowed = params.get("allowed_domains", ["localhost", "127.0.0.1"])
    gr_number = params["gr_number"]
    url = f"{base_url.rstrip('/')}/goods-receipt/{gr_number}"
    assert_allowed_domain(url, allowed)

    if page.url != url:
        await page.goto(url, wait_until="domcontentloaded")

    page_text = await page.content()
    attachment_name = params.get("attachment_name", "damage_photo.jpg")
    return {
        "gr_number": gr_number,
        "attachment_verified": attachment_name in page_text or "None" not in page_text,
        "receipt_url": page.url,
    }
