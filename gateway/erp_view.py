"""Read-only window into the organization's connected ERP, served through Bolo.

The company ERP is a separate system Bolo operates through its web screens. On a deployment it is usually not reachable
from a viewer's browser (it sits on a private address next to Bolo's browser), so signed-in members see it here:
Bolo signs in with the same ERP account its browser uses, every page is fetched with GET only, and links are rewritten
to stay inside this view. Nothing can be submitted from here; receipts are entered only by Bolo after a confirmed,
approved delivery.
"""
from __future__ import annotations

import asyncio
import os
import re
from typing import Any
from urllib.parse import urlparse

import httpx
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response

from gateway.erp_connector import _member, connection

router = APIRouter()
PREFIX = "/api/erp-view"
_clients: dict[str, httpx.AsyncClient] = {}
_locks: dict[str, asyncio.Lock] = {}

BANNER = (
    '<div style="background:#fff7d6;border-bottom:1px solid #d9a400;color:#5c4400;font:12px system-ui,sans-serif;'
    'padding:6px 12px">Read-only view of the company ERP, shown through Bolo. Bolo enters receipts here through these '
    'same screens after a delivery is confirmed and approved.</div>'
)


def _rewrite_html(html: str) -> str:
    # Keep navigation inside this view; neutralize forms (read-only).
    html = re.sub(r'(href|src)="/(?!/)', rf'\1="{PREFIX}/', html)
    html = re.sub(r'<form\b[^>]*>', '<form onsubmit="return false" data-read-only="1">', html, flags=re.I)
    html = re.sub(r'<button\b', '<button disabled title="Read-only view"', html, flags=re.I)
    return re.sub(r"<body([^>]*)>", lambda m: f"<body{m.group(1)}>{BANNER}", html, count=1)


async def _client(tenant_id: str, base_url: str) -> httpx.AsyncClient:
    key = f"{tenant_id}:{base_url}"
    lock = _locks.setdefault(key, asyncio.Lock())
    async with lock:
        client = _clients.get(key)
        if client is None or client.is_closed:
            client = httpx.AsyncClient(base_url=base_url, follow_redirects=False, timeout=10)
            _clients[key] = client
        return client


async def _sign_in(client: httpx.AsyncClient) -> None:
    resp = await client.post("/login", data={"username": os.getenv("ERP_DEMO_USER", "supervisor"),
                                             "password": os.getenv("ERP_DEMO_PASS", "bolo-erp-demo")})
    if resp.status_code not in (302, 303) or "/login" in resp.headers.get("location", ""):
        raise HTTPException(502, "Bolo could not sign in to the company ERP")


@router.get(PREFIX)
def erp_view_root() -> RedirectResponse:
    return RedirectResponse(f"{PREFIX}/goods-receipt")


@router.get(PREFIX + "/{path:path}")
async def erp_view(path: str, request: Request) -> Response:
    member = _member(request)
    if not re.fullmatch(r"(?:goods-receipt(?:/GR-[A-Za-z0-9-]+)?|inventory|suppliers|purchasing)", path):
        raise HTTPException(404, "ERP view not found")
    conn = connection(member["tenant_id"])
    if not conn["enabled"]:
        raise HTTPException(404, "No company ERP is connected to this organization")
    base = conn["base_url"]
    if urlparse(base).scheme not in {"http", "https"}:
        raise HTTPException(400, "Unsupported ERP address")
    query = dict(request.query_params)
    query.pop("bolo_slot", None)
    query.pop("bolo_demo", None)
    if conn.get("ui_version") == "v2":
        query.setdefault("ui", "v2")
    client = await _client(member["tenant_id"], base)
    resp: Any = None
    for attempt in range(2):
        resp = await client.get("/" + path.lstrip("/"), params=query)
        location = resp.headers.get("location", "")
        if resp.status_code in (301, 302, 303, 307) and "/login" in location and attempt == 0:
            await _sign_in(client)
            continue
        break
    if resp.status_code in (301, 302, 303, 307):
        location = resp.headers.get("location", "")
        prefix = urlparse(base).path.rstrip("/")
        if prefix and location.startswith(prefix + "/"): location = location[len(prefix):]
        return RedirectResponse(PREFIX + location if location.startswith("/") else f"{PREFIX}/goods-receipt")
    kind = resp.headers.get("content-type", "")
    if "text/html" in kind:
        prefix = urlparse(base).path.rstrip("/")
        html = resp.text.replace('="' + prefix + '/', '="/') if prefix else resp.text
        html = _rewrite_html(html)
        if member.get('demo_sandbox'):
            html = re.sub(r'(href|src)="(' + re.escape(PREFIX) + r'[^"?]*)([^"]*)"', lambda m: f'{m[1]}="{m[2]}{m[3]}{"&amp;" if "?" in m[3] else "?"}bolo_demo=1&amp;bolo_slot=3"', html)
        return HTMLResponse(html, status_code=resp.status_code)
    return Response(resp.content, status_code=resp.status_code, media_type=kind or None)


async def close_clients() -> None:
    for client in list(_clients.values()):
        await client.aclose()
    _clients.clear()
