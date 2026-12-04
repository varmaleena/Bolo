"""Playwright acceptance tests for Demo ERP (Phase 1): ui=v1, ui=v2, amend/void, validation, and reset."""

from __future__ import annotations

import os
import subprocess
import time
import urllib.request
from pathlib import Path

import pytest
from playwright.sync_api import sync_playwright

import tempfile as _tempfile
_ERP_TEST_DATA = _tempfile.mkdtemp(prefix="bolo-erp-test-")

ROOT = Path(__file__).resolve().parent.parent
ERP_DIR = ROOT / "apps" / "erp-demo"
ERP_PORT = 3011
BASE_URL = f"http://127.0.0.1:{ERP_PORT}"


def wait_for_erp(timeout_s: float = 15.0) -> None:
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(f"{BASE_URL}/healthz", timeout=1.5) as resp:
                if resp.status == 200:
                    return
        except Exception:
            pass
        time.sleep(0.2)
    raise RuntimeError("Demo ERP did not become healthy in time")


def reset_erp_db() -> float:
    t0 = time.time()
    subprocess.check_call(["node", "src/seed.js"], cwd=ERP_DIR, env={**os.environ, "ERP_DATA_DIR": _ERP_TEST_DATA})
    return time.time() - t0


@pytest.fixture(scope="module")
def erp_server():
    reset_erp_db()
    env = {**os.environ, "PORT": str(ERP_PORT), "ERP_DATA_DIR": _ERP_TEST_DATA}
    proc = subprocess.Popen(["node", "src/server.js"], cwd=ERP_DIR, env=env)
    try:
        wait_for_erp()
        yield BASE_URL
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()


def test_erp_v1_workflow_amend_void_and_reset(erp_server: str):
    reset_time = reset_erp_db()
    assert reset_time < 10.0

    dummy_photo = ROOT / "apps" / "erp-demo" / "data" / "test_damage_v1.jpg"
    dummy_photo.parent.mkdir(parents=True, exist_ok=True)
    dummy_photo.write_bytes(b"fake-jpeg-bytes")

    t0 = time.time()
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page()

        # Login
        page.goto(f"{erp_server}/login")
        page.fill("#username", os.getenv("ERP_DEMO_USER", "supervisor"))
        page.fill("#password", os.getenv("ERP_DEMO_PASS", "bolo-erp-demo"))
        page.click("#login-submit")
        page.wait_for_url(f"{erp_server}/goods-receipt")

        # Verify v1 label & selector
        assert page.locator("label[for='cartons_received']").inner_text() == "Cartons received"

        # Fill Goods Receipt (v1)
        page.fill("#supplier", "Sharma Traders")
        page.select_option("#po_ref", "PO-2026-001")
        assert page.input_value("#unit_price") == "4200"
        page.fill("#cartons_received", "28")
        page.fill("#cartons_damaged", "3")
        page.set_input_files("#attachment", str(dummy_photo))
        page.fill("#remarks", "3 cartons water damaged")
        page.click("#submit-gr-btn")

        page.wait_for_url(f"{erp_server}/goods-receipt/GR-1042")
        assert page.locator("#receipt-status").inner_text() == "SUBMITTED"
        assert page.locator("#detail-supplier").inner_text() == "Sharma Traders"
        assert page.locator("#detail-received").inner_text() == "28"
        assert page.locator("#detail-damaged").inner_text() == "3"

        elapsed_v1 = time.time() - t0
        assert elapsed_v1 < 20.0, f"v1 workflow took {elapsed_v1:.2f}s (> 20s)"

        # Amend receipt
        page.fill("#amend_received", "29")
        page.fill("#amend_damaged", "2")
        page.click("#amend-submit-btn")
        assert page.locator("#receipt-status").inner_text() == "AMENDED"
        assert page.locator("#detail-received").inner_text() == "29"

        # Void receipt (undo)
        page.click("#void-receipt-btn")
        assert page.locator("#receipt-status").inner_text() == "VOIDED"

        # Inline validation check
        page.goto(f"{erp_server}/goods-receipt")
        page.fill("#supplier", "Sharma Traders")
        page.select_option("#po_ref", "PO-2026-001")
        page.fill("#cartons_received", "5")
        page.fill("#cartons_damaged", "10")
        page.click("#submit-gr-btn")
        assert page.locator(".field-error").count() >= 1

        browser.close()

    # Reset restores seed data (GR-1042 removed, GR-1041 intact)
    reset_erp_db()
    with urllib.request.urlopen(f"{erp_server}/internal/receipts/GR-1041") as resp:
        assert resp.status == 200
    with pytest.raises(Exception):
        urllib.request.urlopen(f"{erp_server}/internal/receipts/GR-1042")


def test_erp_v2_workflow_with_different_selectors(erp_server: str):
    reset_erp_db()
    dummy_photo = ROOT / "apps" / "erp-demo" / "data" / "test_damage_v2.jpg"
    dummy_photo.parent.mkdir(parents=True, exist_ok=True)
    dummy_photo.write_bytes(b"fake-jpeg-bytes")

    t0 = time.time()
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page()

        page.goto(f"{erp_server}/login?ui=v2")
        page.fill("#username", os.getenv("ERP_DEMO_USER", "supervisor"))
        page.fill("#password", os.getenv("ERP_DEMO_PASS", "bolo-erp-demo"))
        page.click("#login-submit")
        page.wait_for_url(f"{erp_server}/goods-receipt?ui=v2")

        # Verify v2 renamed label & different selectors
        assert page.locator("label[for='qty_received']").inner_text() == "Qty received"
        assert page.locator("#cartons_received").count() == 0
        assert page.locator("#submit-gr-btn").count() == 0

        # Verify field moved after #cartons_damaged in DOM order
        order = page.evaluate(
            """() => {
                const inputs = Array.from(document.querySelectorAll('input[type="number"]')).map(el => el.id);
                return inputs;
            }"""
        )
        assert order.index("qty_received") > order.index("cartons_damaged")

        # Fill Goods Receipt (v2)
        page.fill("#supplier", "Sharma Traders")
        page.select_option("#po_ref", "PO-2026-001")
        page.fill("#qty_received", "28")
        page.fill("#cartons_damaged", "3")
        page.set_input_files("#attachment", str(dummy_photo))
        page.fill("#remarks", "v2 layout test")
        page.click("#submit-receipt-v2")

        page.wait_for_url(f"{erp_server}/goods-receipt/GR-1042?ui=v2")
        assert page.locator("#receipt-status").inner_text() == "SUBMITTED"

        elapsed_v2 = time.time() - t0
        assert elapsed_v2 < 20.0, f"v2 workflow took {elapsed_v2:.2f}s (> 20s)"

        browser.close()
