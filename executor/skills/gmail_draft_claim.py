"""Fast-path Playwright skill: gmail.draft_claim."""

from __future__ import annotations

from typing import Any

from playwright.async_api import Page

from executor.skills.base import assert_allowed_domain, register_skill


@register_skill("gmail", "draft_claim")
async def gmail_draft_claim(page: Page, params: dict[str, Any]) -> dict[str, Any]:
    """Draft a supplier damage claim email in Gmail UI."""
    gmail_url = params["gmail_base_url"]
    allowed = params.get("allowed_domains", ["localhost", "127.0.0.1", "mail.google.com"])
    assert_allowed_domain(gmail_url, allowed)

    await page.goto(f"{gmail_url.rstrip('/')}/gmail", wait_until="domcontentloaded")
    await page.fill("#email-to", str(params["to_email"]))
    await page.fill("#email-subject", str(params["subject"]))
    await page.fill("#email-body", str(params["body"]))
    if params.get("attachment_name"):
        await page.fill("#email-attachment", str(params["attachment_name"]))
    await page.click("#save-draft-btn")
    await page.wait_for_url("**/gmail/draft/**")

    draft_id = (await page.locator("#draft-id").inner_text()).strip()
    return {"draft_id": draft_id, "draft_url": page.url}
