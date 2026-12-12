"""Post confirmed receipts into the organization's existing web ERP by operating its UI (no API integration).

Bolo's own records stay the system of record. After a task is committed there, this connector enters the same goods
receipt in the company's ERP through a real browser: the recorded skill first, then a skill Bolo learned earlier, then
Gemini computer use when the screen has changed. The worker's spoken confirmation authorises this commit; credentials
are injected by Playwright, never typed by the model; the browser may only visit the configured ERP host.

States on the task (`erp_post.status`): pending -> running -> posted | failed. A receipt that already has an external
GR number is never submitted again.
"""

from __future__ import annotations

import asyncio
import logging
import os
import time
from pathlib import Path
from typing import Any, Awaitable, Callable
from urllib.parse import urlparse

from fastapi import APIRouter, HTTPException, Request

from agents.contracts import Step
from agents.firestore_schema import get_store

log = logging.getLogger(__name__)
router = APIRouter()

Emit = Callable[[dict[str, Any]], Awaitable[None]]
SCREENSHOT_DIR = Path(__file__).resolve().parent.parent / "artifacts" / "screenshots"

_drivers: dict[str, Any] = {}
_driver_locks: dict[int, asyncio.Lock] = {}
_running: set[str] = set()
# One ERP browser types one receipt at a time; a second approval waits its turn instead of typing into the same form.
_post_locks: dict[str, asyncio.Lock] = {}


def connection(tenant_id: str) -> dict[str, Any]:
    """The organization's connected ERP. Organization settings win; BOLO_CONNECTED_ERP_URL is the deployment default."""
    sandbox = bool((get_store().get_doc("tenants", tenant_id) or {}).get("demo_sandbox"))
    row = {} if sandbox else get_store().get_doc("erp_connections", tenant_id) or {}
    internal = os.getenv("BOLO_INTERNAL_ERP", "0") == "1"
    internal_url = os.getenv("BOLO_INTERNAL_ERP_URL", "http://127.0.0.1:3001").rstrip("/") + "/tenant/" + tenant_id
    base_url = row.get("base_url") or (internal_url if internal else "" if sandbox else os.getenv("BOLO_CONNECTED_ERP_URL", ""))
    return {
        "enabled": bool(base_url) and row.get("enabled", True),
        "base_url": base_url.rstrip("/"),
        "label": row.get("label") or "Company ERP",
        # The demo ERP can rename its fields (?ui=v2) to show Gemini computer use recovering a changed screen.
        "internal": internal and base_url == internal_url,
        "ui_version": ((get_store().get_doc('tenants',tenant_id) or {}).get('demo_erp_ui') if sandbox else None) or row.get("ui_version") or os.getenv("BOLO_CONNECTED_ERP_UI", "v1"),
    }


async def _driver_for(tenant_id: str, host: str, emit: Emit) -> Any:
    from executor.playwright_driver import PlaywrightDriver

    lock = _driver_locks.setdefault(id(asyncio.get_running_loop()), asyncio.Lock())
    async with lock:
        # A browser belongs to the event loop that started it.
        key = f"{tenant_id}:{host}:{id(asyncio.get_running_loop())}"
        if key not in _drivers:

            loop = asyncio.get_running_loop()

            def sink(event: dict[str, Any]) -> None:
                if event.get("type") == "screenshot" and event.get("path"):
                    event = {**event, "url": f"/api/screenshots/{Path(event['path']).name}"}
                    task_id = event.get("task_id")
                    task = get_store().get_doc("tasks", task_id) if task_id else None
                    if task and task.get("tenant_id") == tenant_id:
                        get_store().update_doc("tasks", task_id, {"erp_browser_frame": {
                            "url": event["url"], "step_id": event.get("step_id"),
                            "captured_at": __import__("time").time(),
                        }})
                payload = {**event, "tenant_id": tenant_id, "channel": "erp_post"}
                # Computer use reports from a worker thread; hand its events to the gateway's loop either way.
                try:
                    running = asyncio.get_running_loop()
                except RuntimeError:
                    running = None
                if running is loop:
                    loop.create_task(emit(payload))
                elif not loop.is_closed():
                    loop.call_soon_threadsafe(lambda: loop.create_task(emit(payload)))

            SCREENSHOT_DIR.mkdir(parents=True, exist_ok=True)
            driver = PlaywrightDriver(
                tenant_id=tenant_id,
                allowed_domains=[host],
                screenshot_dir=SCREENSHOT_DIR,
                store=get_store(),
                event_sink=sink,
                headless=os.getenv("BOLO_BROWSER_HEADLESS", "1") != "0",
            )
            await driver.start()
            _drivers[key] = driver
        return _drivers[key]


def _audit(task: dict[str, Any], event: str, details: dict[str, Any]) -> None:
    from gateway.real_workflow import audit
    from agents.transactions import put  # noqa: F401  (audit returns a write)

    write = audit(task, event, details)
    get_store().atomic_commit([write], [])


def _set_status(task_id: str, **fields: Any) -> dict[str, Any]:
    store = get_store()
    task = store.get_doc("tasks", task_id) or {}
    state = {**(task.get("erp_post") or {}), **fields, "updated_at": time.time()}
    store.update_doc("tasks", task_id, {"erp_post": state})
    return state


def _step_for(task: dict[str, Any], conn: dict[str, Any]) -> Step:
    ent = task["entities"]
    remarks = (
        f"Bolo {task.get('gr_number')}: received {ent['cartons_received']}, damaged {ent['cartons_damaged']}"
        + (f", PO {ent.get('po_ref')}" if ent.get("po_ref") else "")
    )
    return Step(
        id="erp_post",
        app="erp",
        action="create_goods_receipt",
        params={
            "erp_base_url": conn["base_url"],
            "supplier": ent["supplier"],
            "po_ref": ent.get("po_ref") or "",
            "cartons_received": ent["cartons_received"],
            "cartons_damaged": ent["cartons_damaged"],
            "remarks": remarks,
            "ui_version": conn["ui_version"],
            # The worker confirmed exactly these values by voice; computer use may acknowledge a Submit safety prompt.
            "human_confirmed_commit": "worker_read_back",
        },
        expected_state=(
            f"Goods receipt shows Supplier {ent['supplier']}, Received {ent['cartons_received']}, "
            f"Damaged {ent['cartons_damaged']}"
        ),
        compensation="void_goods_receipt",
    )


async def post_to_erp(task_id: str, emit: Emit) -> dict[str, Any] | None:
    """Enter a committed Bolo receipt in the connected ERP. Safe to call repeatedly."""
    store = get_store()
    task = store.get_doc("tasks", task_id)
    if not task or task.get("status") != "done":
        return None
    conn = connection(task["tenant_id"])
    if not conn["enabled"]:
        return None
    current = task.get("erp_post") or {}
    if current.get("status") == "posted" or current.get("external_gr"):
        return current
    if task_id in _running:
        # Another call is already posting this receipt: wait for its result instead of posting twice.
        deadline = time.time() + 300
        while task_id in _running and time.time() < deadline:
            await asyncio.sleep(0.2)
        return (store.get_doc("tasks", task_id) or {}).get("erp_post")
    _running.add(task_id)
    host = urlparse(conn["base_url"]).hostname or ""
    try:
        from datetime import datetime, timezone
        started_at=datetime.now(timezone.utc).isoformat()
        state = _set_status(task_id, status="running", target=conn["label"], attempts=current.get("attempts", 0) + 1,started_at=started_at,finished_at=None)
        await emit({"type": "erp_post", "task_id": task_id, "tenant_id": task["tenant_id"], **state})
        await emit({"type": "step_update", "task_id": task_id, "tenant_id": task["tenant_id"], "step_id": "erp_post",
                    "app": "erp", "action": "post_to_company_erp", "status": "running"})
        driver = await _driver_for(task["tenant_id"], host, emit)
        turn = _post_locks.setdefault(f"{task['tenant_id']}:{host}:{id(asyncio.get_running_loop())}", asyncio.Lock())
        if turn.locked():
            await emit({"type": "erp_post", "task_id": task_id, "tenant_id": task["tenant_id"],
                        **_set_status(task_id, status="queued")})
        async with turn:
            if (store.get_doc("tasks", task_id) or {}).get("erp_post", {}).get("status") == "queued":
                await emit({"type": "erp_post", "task_id": task_id, "tenant_id": task["tenant_id"],
                            **_set_status(task_id, status="running")})
            if conn.get("internal"):
                import httpx
                ent = task["entities"]
                if (task.get("currency") or "INR") != "INR": raise ValueError("The internal ERP uses INR. Currency conversion is not automatic.")
                price = task.get("unit_price") or ent.get("unit_price")
                if price is None and len(ent.get("items") or []) == 1: price = ent["items"][0].get("unit_price")
                source_quantity=(task.get("source_document") or {}).get("invoice_qty")
                if price is None or not ent.get("po_ref") or source_quantity is None:
                    raise ValueError("The connected ERP needs a readable PO reference, document quantity and unit price; Bolo records remain saved.")
                async with httpx.AsyncClient(timeout=10) as catalog:
                    response = await catalog.post(conn["base_url"] + "/internal/catalog",headers={"X-Bolo-Internal-Key":os.getenv("BOLO_INTERNAL_ERP_KEY", "")},json={"supplier":ent["supplier"],"po_ref":ent["po_ref"],"unit_price":str(price),"quantity":source_quantity,"description":((ent.get("items") or [{}])[0]).get("description") or "Uploaded delivery"})
                    response.raise_for_status()
            if (store.get_doc('tasks',task_id) or {}).get('status') != 'done':
                return _set_status(task_id,status='cancelled')
            result = await driver.execute_step(task_id, _step_for(task, conn))
        external_gr = (result.output or {}).get("gr_number")
        status = "posted" if result.status in {"done", "skipped_idempotent"} else "failed"
        if status == "failed" and external_gr:
            # The receipt exists in the ERP even though verification failed: never submit it again.
            status = "posted_unverified"
        state = _set_status(
            task_id,
            status=status,
            external_gr=external_gr,
            path=result.path,
            duration_ms=result.duration_ms,
            learned_skill_id=result.learned_skill_id,
            verifier_verdict=result.verifier_verdict,
            verification=result.verification,
            finished_at=datetime.now(timezone.utc).isoformat(),
            error=None if status != "failed" else (result.error or "ERP posting failed"),
        )
        if (store.get_doc('tasks',task_id) or {}).get('status') == 'undone' and external_gr:
            _set_status(task_id,status='void_pending')
            return await void_internal_post(task_id,emit)
        from gateway.delivery_case import record_erp_milestone
        await asyncio.to_thread(record_erp_milestone,task_id)
        if status == 'posted':
            from gateway.delivery_case import sync_inventory
            await sync_inventory(task_id)
        _audit(task, f"erp_post.{status}", {"external_gr": external_gr, "path": result.path,
                                           "duration_ms": result.duration_ms, "target": conn["label"]})
        await emit({"type": "erp_post", "task_id": task_id, "tenant_id": task["tenant_id"], **state})
        await emit({"type": "step_update", "task_id": task_id, "tenant_id": task["tenant_id"], "step_id": "erp_post",
                    "app": "erp", "action": "post_to_company_erp", "status": "done" if status != "failed" else "failed",
                    "path": result.path, "duration_ms": result.duration_ms, "error": state.get("error")})
        try:
            from voice.live_agent import notify_task_outcome

            how = {"computer_use": "The ERP screen had changed, so Gemini computer use completed the form",
                   "learned_skill": "Bolo reused the step it learned earlier"}.get(result.path or "", "")
            await notify_task_outcome(
                task_id,
                (f"The ERP returned receipt {external_gr}, but verification did not complete. Ask the manager to verify it. Do not describe it as verified success."
                 if status == "posted_unverified" else
                 f"The receipt was also entered in the company ERP as {external_gr}. {how}. Tell the worker in one short sentence."
                 if status != "failed" else
                 "Entering the receipt in the company ERP failed; Bolo's own record is saved and the manager can retry. "
                 "Tell the worker in one short sentence."),
            )
        except Exception:
            pass
        return state
    except Exception as exc:  # the Bolo record is already committed; only the external copy failed
        log.exception("ERP posting failed for %s", task_id)
        state = _set_status(task_id, status="failed", error=f"{type(exc).__name__}: {str(exc)[:300]}")
        _audit(task, "erp_post.failed", {"error": state["error"]})
        await emit({"type": "erp_post", "task_id": task_id, "tenant_id": task["tenant_id"], **state})
        await emit({"type": "step_update", "task_id": task_id, "tenant_id": task["tenant_id"], "step_id": "erp_post",
                    "app": "erp", "action": "post_to_company_erp", "status": "failed", "error": state["error"]})
        return state
    finally:
        _running.discard(task_id)


def schedule(task_id: str, emit: Emit) -> None:
    """Run the ERP posting in the background so the worker's confirmation returns immediately."""
    try:
        asyncio.get_running_loop().create_task(post_to_erp(task_id, emit))
    except RuntimeError:
        pass


async def resume_pending(emit: Emit) -> None:
    """After a restart, retry receipts whose ERP posting never finished (never ones that already have a GR)."""
    for undone in get_store().query_docs('tasks',{'status':'undone'}):
        if (undone.get('erp_post') or {}).get('status')=='void_pending': await void_internal_post(undone['task_id'],emit)
    for task in get_store().query_docs("tasks", {"status": "done"}):
        state = task.get("erp_post") or {}
        if state.get("status") in {"pending", "running"} and not state.get("external_gr"):
            await post_to_erp(task["task_id"], emit)


async def void_internal_post(task_id: str, emit: Emit) -> dict[str, Any] | None:
    import httpx
    task=get_store().get_doc('tasks',task_id) or {}
    state=task.get('erp_post') or {}
    if task.get('status')!='undone' or not state.get('external_gr'): return state
    conn=connection(task['tenant_id'])
    if not conn.get('internal'): return state
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            response=await client.post(conn['base_url']+'/internal/void',headers={'X-Bolo-Internal-Key':os.getenv('BOLO_INTERNAL_ERP_KEY','')},json={'gr_number':state['external_gr']})
            response.raise_for_status()
        state=_set_status(task_id,status='voided',error=None)
        _audit(task,'erp_post.voided',{'external_gr':state['external_gr']})
    except Exception:
        state=_set_status(task_id,status='void_pending',error='ERP reversal is pending; Bolo records are voided.')
    await emit({'type':'erp_post','task_id':task_id,'tenant_id':task['tenant_id'],**state})
    return state


async def close_drivers() -> None:
    for driver in list(_drivers.values()):
        try:
            await driver.close()
        except Exception:
            pass
    _drivers.clear()


# --- Administration and retry API -----------------------------------------------------------------------------


def _member(request: Request) -> dict[str, Any]:
    from gateway.identity import current_identity

    member = current_identity.get() or getattr(request.state, "identity", None)
    if not member:
        raise HTTPException(401, "Sign in required")
    return member


@router.get("/api/erp-connection")
def get_erp_connection(request: Request) -> dict[str, Any]:
    member = _member(request)
    return connection(member["tenant_id"])


@router.put("/api/erp-connection")
def put_erp_connection(data: dict[str, Any], request: Request) -> dict[str, Any]:
    member = _member(request)
    if member.get("access_role") not in {"admin", "owner"}:
        raise HTTPException(403, "Only administrators can change the ERP connection")
    base_url = str(data.get("base_url") or "").strip()
    parsed = urlparse(base_url)
    if base_url and (parsed.scheme not in {"http", "https"} or not parsed.hostname):
        raise HTTPException(422, "Enter the ERP web address, for example https://erp.example.com")
    row = {
        "tenant_id": member["tenant_id"],
        "base_url": base_url,
        "enabled": bool(data.get("enabled", True)),
        "label": str(data.get("label") or "Company ERP")[:80],
        "ui_version": "v2" if data.get("ui_version") == "v2" else "v1",
        "updated_by": member.get("uid"),
        "updated_at": time.time(),
    }
    get_store().set_doc("erp_connections", member["tenant_id"], row)
    return connection(member["tenant_id"])


@router.get("/api/tasks/{task_id}/erp-post")
def get_erp_post(task_id: str, request: Request) -> dict[str, Any]:
    member = _member(request)
    task = get_store().get_doc("tasks", task_id)
    if not task or task.get("tenant_id") != member["tenant_id"]:
        raise HTTPException(404, "Task not found")
    conn = connection(member["tenant_id"])
    return {"configured": conn["enabled"], "target": conn["label"], **(task.get("erp_post") or {})}


@router.post("/api/tasks/{task_id}/erp-post/retry")
async def retry_erp_post(task_id: str, request: Request) -> dict[str, Any]:
    member = _member(request)
    if member.get("access_role") not in {"manager", "admin", "owner"}:
        raise HTTPException(403, "Only managers can retry ERP posting")
    task = get_store().get_doc("tasks", task_id)
    if not task or task.get("tenant_id") != member["tenant_id"]:
        raise HTTPException(404, "Task not found")
    state = task.get("erp_post") or {}
    if state.get("external_gr"):
        raise HTTPException(409, f"Already in the ERP as {state['external_gr']}")
    from gateway.main import ws_manager

    return await post_to_erp(task_id, ws_manager.broadcast) or {"status": "not_configured"}
