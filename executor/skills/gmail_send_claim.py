"""Fast-path Playwright skill: gmail.send_claim."""

from __future__ import annotations

from typing import Any

from playwright.async_api import Page

from executor.skills.base import assert_allowed_domain, register_skill


@register_skill("gmail", "send_claim")
async def gmail_send_claim(page: Page, params: dict[str, Any]) -> dict[str, Any]:
    """Send an approved supplier damage claim draft in Gmail UI."""
    gmail_url = params["gmail_base_url"]
    allowed = params.get("allowed_domains", ["localhost", "127.0.0.1", "mail.google.com"])
    draft_id = params["draft_id"]
    draft_url = f"{gmail_url.rstrip('/')}/gmail/draft/{draft_id}"
    assert_allowed_domain(draft_url, allowed)

    if page.url != draft_url:
        await page.goto(draft_url, wait_until="domcontentloaded")

    await page.click("#send-email-btn")
    await page.wait_for_url("**/gmail/sent/**")

    thread_id = (await page.locator("#sent-thread-id").inner_text()).strip()
    return {"thread_id": thread_id, "thread_url": page.url}
