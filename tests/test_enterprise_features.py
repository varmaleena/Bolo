"""Unit tests for enterprise hardening: JWT RBAC, Secret Manager, MediaStorage, WhatsApp/FCM."""

from __future__ import annotations

import asyncio
from pathlib import Path

import pytest
from fastapi import HTTPException

from gateway.auth import decode_session_token, issue_session_token, require_role
from gateway.notifier import FCMPushAdapter, WhatsAppCloudAdapter
from gateway.secrets import get_secret
from gateway.storage import MediaStorage


def test_jwt_session_and_rbac():
    tok = issue_session_token(subject="Priya", tenant_id="demo-warehouse", role="manager")
    claims = decode_session_token(tok)
    assert claims["sub"] == "Priya"
    assert claims["role"] == "manager"
    require_role(claims, {"manager", "admin"})

    with pytest.raises(HTTPException) as exc:
        require_role(claims, {"admin"})
    assert exc.value.status_code == 403


def test_secret_manager_env_fallback(monkeypatch):
    monkeypatch.setenv("BOLO_TEST_SECRET", "top-secret-val")
    assert get_secret("bolo-test-secret") == "top-secret-val"
    assert get_secret("missing-secret", default="fallback") == "fallback"


def test_media_storage_local_save():
    test_dir = Path("artifacts/test_storage")
    storage = MediaStorage(local_dir=test_dir)
    url = storage.save_bytes("sample.jpg", b"jpeg-bytes")
    assert url == "/api/uploads/sample.jpg"
    assert (test_dir / "sample.jpg").read_bytes() == b"jpeg-bytes"


def test_whatsapp_and_fcm_adapters_simulated():
    wa = WhatsAppCloudAdapter()
    fcm = FCMPushAdapter()

    async def _run():
        r1 = await wa.send(
            recipient="manager",
            title="Approval Needed",
            body="Claim ₹12,600",
            data={"approval_id": "apr-1"},
        )
        r2 = await fcm.send(
            recipient="worker",
            title="Approved",
            body="Claim sent",
            data={"task_id": "t-1"},
        )
        return r1, r2

    r1, r2 = asyncio.run(_run())
    assert r1["channel"] == "whatsapp_simulated"
    assert r1["payload"]["type"] == "interactive"
    assert r2["channel"] == "fcm_simulated"
