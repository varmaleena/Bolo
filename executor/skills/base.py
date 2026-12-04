"""Skill registry and shared Playwright helpers."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Awaitable, Callable
from urllib.parse import urlparse

from playwright.async_api import Page

SkillFn = Callable[[Page, dict[str, Any]], Awaitable[dict[str, Any]]]

_SKILL_REGISTRY: dict[tuple[str, str], SkillFn] = {}


def register_skill(app: str, action: str) -> Callable[[SkillFn], SkillFn]:
    """Decorator to register a fast-path Playwright skill for (app, action)."""

    def _decorator(fn: SkillFn) -> SkillFn:
        _SKILL_REGISTRY[(app, action)] = fn
        return fn

    return _decorator


def get_skill(app: str, action: str) -> SkillFn | None:
    """Look up a registered skill for (app, action)."""
    return _SKILL_REGISTRY.get((app, action))


def list_skills() -> list[tuple[str, str]]:
    """Return all registered (app, action) pairs."""
    return sorted(_SKILL_REGISTRY.keys())


def assert_allowed_domain(url: str, allowed_domains: list[str]) -> None:
    """Verify URL host is in the tenant's domain allowlist."""
    parsed = urlparse(url)
    host = (parsed.hostname or "").lower()
    if host not in {d.lower() for d in allowed_domains}:
        raise PermissionError(f"Domain '{host}' is not in tenant allowlist: {allowed_domains}")


async def capture_step_screenshot(page: Page, screenshot_dir: Path, task_id: str, step_id: str) -> str:
    """Capture a PNG screenshot for a step and return its file path."""
    screenshot_dir.mkdir(parents=True, exist_ok=True)
    out_path = screenshot_dir / f"{task_id}_{step_id}.png"
    await page.screenshot(path=str(out_path), full_page=False)
    return str(out_path)
