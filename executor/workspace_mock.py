"""Local Playwright-operable mock web UI for Gmail and Google Sheets.

Used in local development and automated acceptance tests when live Workspace
OAuth credentials are not configured (SPEC.md section 7 & 11).
"""

from __future__ import annotations

import html
import threading
import time
import uuid
from typing import Any

import uvicorn
from fastapi import FastAPI, Form
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse


class WorkspaceMockState:
    def __init__(self) -> None:
        self.drafts: dict[str, dict[str, Any]] = {}
        self.sent: dict[str, dict[str, Any]] = {}
        self.sheet_rows: list[dict[str, Any]] = []

    def reset(self) -> None:
        self.drafts.clear()
        self.sent.clear()
        self.sheet_rows.clear()


state = WorkspaceMockState()
mock_app = FastAPI(title="Bolo Workspace Mock UI")


@mock_app.get("/healthz")
def healthz() -> dict[str, str]:
    return {"status": "ok", "service": "workspace-mock"}


@mock_app.get("/gmail", response_class=HTMLResponse)
def gmail_home() -> str:
    draft_items = "".join(
        f"<li><a href='/gmail/draft/{d['id']}'>{html.escape(d['subject'])} ({html.escape(d['to'])})</a></li>"
        for d in state.drafts.values()
    )
    sent_items = "".join(
        f"<li><strong>{html.escape(s['id'])}</strong>: {html.escape(s['subject'])} &rarr; {html.escape(s['to'])}</li>"
        for s in state.sent.values()
    )
    return f"""<!DOCTYPE html>
<html lang="en">
<head><meta charset="UTF-8"><title>Gmail (Test Workspace)</title></head>
<body style="font-family:Arial,sans-serif;margin:20px;">
  <h1>Gmail &mdash; Test Workspace</h1>
  <form method="POST" action="/gmail/draft" id="compose-form">
    <div><label for="email-to">To</label><br><input id="email-to" name="to" required style="width:360px;"></div>
    <div><label for="email-subject">Subject</label><br><input id="email-subject" name="subject" required style="width:360px;"></div>
    <div><label for="email-body">Body</label><br><textarea id="email-body" name="body" rows="5" style="width:360px;"></textarea></div>
    <div><label for="email-attachment">Attachment</label><br><input id="email-attachment" name="attachment_name" placeholder="damage_photo.jpg"></div>
    <button type="submit" id="save-draft-btn" style="margin-top:8px;">Save Draft</button>
  </form>
  <h2>Drafts</h2><ul id="drafts-list">{draft_items}</ul>
  <h2>Sent</h2><ul id="sent-list">{sent_items}</ul>
</body>
</html>"""


@mock_app.post("/gmail/draft")
def gmail_save_draft(
    to: str = Form(...),
    subject: str = Form(...),
    body: str = Form(""),
    attachment_name: str = Form(""),
) -> RedirectResponse:
    draft_id = f"draft-{uuid.uuid4().hex[:8]}"
    state.drafts[draft_id] = {
        "id": draft_id,
        "to": to,
        "subject": subject,
        "body": body,
        "attachment_name": attachment_name,
    }
    return RedirectResponse(url=f"/gmail/draft/{draft_id}", status_code=303)


@mock_app.get("/gmail/draft/{draft_id}", response_class=HTMLResponse)
def gmail_view_draft(draft_id: str) -> str:
    draft = state.drafts.get(draft_id)
    if not draft:
        return "<h1>Draft not found</h1>"
    return f"""<!DOCTYPE html>
<html lang="en">
<head><meta charset="UTF-8"><title>Draft {html.escape(draft_id)}</title></head>
<body style="font-family:Arial,sans-serif;margin:20px;">
  <h1>Draft <span id="draft-id">{html.escape(draft_id)}</span></h1>
  <p><strong>To:</strong> <span id="draft-to">{html.escape(draft['to'])}</span></p>
  <p><strong>Subject:</strong> <span id="draft-subject">{html.escape(draft['subject'])}</span></p>
  <p><strong>Attachment:</strong> <span id="draft-attachment">{html.escape(draft['attachment_name'])}</span></p>
  <pre id="draft-body">{html.escape(draft['body'])}</pre>
  <form method="POST" action="/gmail/send/{html.escape(draft_id)}">
    <button type="submit" id="send-email-btn">Send Claim Email</button>
  </form>
</body>
</html>"""


@mock_app.post("/gmail/send/{draft_id}")
def gmail_send_draft(draft_id: str) -> RedirectResponse:
    draft = state.drafts.pop(draft_id, None)
    if not draft:
        return RedirectResponse(url="/gmail", status_code=303)
    thread_id = f"thread-{uuid.uuid4().hex[:8]}"
    state.sent[thread_id] = {**draft, "id": thread_id}
    return RedirectResponse(url=f"/gmail/sent/{thread_id}", status_code=303)


@mock_app.get("/gmail/sent/{thread_id}", response_class=HTMLResponse)
def gmail_view_sent(thread_id: str) -> str:
    msg = state.sent.get(thread_id)
    if not msg:
        return "<h1>Sent message not found</h1>"
    return f"""<!DOCTYPE html>
<html lang="en">
<head><meta charset="UTF-8"><title>Sent {html.escape(thread_id)}</title></head>
<body style="font-family:Arial,sans-serif;margin:20px;">
  <h1>Message Sent</h1>
  <p>Thread ID: <strong id="sent-thread-id">{html.escape(thread_id)}</strong></p>
  <p>To: <span id="sent-to">{html.escape(msg['to'])}</span></p>
  <p>Subject: <span id="sent-subject">{html.escape(msg['subject'])}</span></p>
</body>
</html>"""


@mock_app.get("/sheets", response_class=HTMLResponse)
def sheets_home() -> str:
    rows_html = "".join(
        f"<tr><td>{html.escape(r['task_id'])}</td><td>{html.escape(r['supplier'])}</td>"
        f"<td>{html.escape(r['po_ref'])}</td><td>{r['received']}</td><td>{r['damaged']}</td>"
        f"<td>₹{r['claim_inr']}</td><td>{html.escape(r['approval_status'])}</td></tr>"
        for r in state.sheet_rows
    )
    return f"""<!DOCTYPE html>
<html lang="en">
<head><meta charset="UTF-8"><title>Shortages &amp; Claims - Google Sheets Mock</title></head>
<body style="font-family:Arial,sans-serif;margin:20px;">
  <h1>Shortages &amp; Claims</h1>
  <form method="POST" action="/sheets/append" id="sheets-append-form">
    <input id="sheet-date" name="date" placeholder="Date" required>
    <input id="sheet-task-id" name="task_id" placeholder="Task ID" required>
    <input id="sheet-supplier" name="supplier" placeholder="Supplier" required>
    <input id="sheet-po" name="po_ref" placeholder="PO" required>
    <input id="sheet-received" name="received" type="number" placeholder="Received" required>
    <input id="sheet-damaged" name="damaged" type="number" placeholder="Damaged" required>
    <input id="sheet-claim" name="claim_inr" type="number" step="0.01" placeholder="Claim INR" required>
    <input id="sheet-approval" name="approval_status" placeholder="Approval status" required>
    <input id="sheet-approver" name="approver" placeholder="Approver" required>
    <input id="sheet-thread" name="email_thread_link" placeholder="Email thread link">
    <button type="submit" id="append-row-btn">Append Row</button>
  </form>
  <table border="1" cellpadding="6" style="margin-top:14px;border-collapse:collapse;" id="shortages-table">
    <thead><tr><th>Task ID</th><th>Supplier</th><th>PO</th><th>Received</th><th>Damaged</th><th>Claim ₹</th><th>Status</th></tr></thead>
    <tbody>{rows_html}</tbody>
  </table>
</body>
</html>"""


@mock_app.post("/sheets/append")
def sheets_append(
    date: str = Form(...),
    task_id: str = Form(...),
    supplier: str = Form(...),
    po_ref: str = Form(...),
    received: int = Form(...),
    damaged: int = Form(...),
    claim_inr: float = Form(...),
    approval_status: str = Form(...),
    approver: str = Form(...),
    email_thread_link: str = Form(""),
) -> RedirectResponse:
    state.sheet_rows.append(
        {
            "row_index": len(state.sheet_rows) + 1,
            "date": date,
            "task_id": task_id,
            "supplier": supplier,
            "po_ref": po_ref,
            "received": received,
            "damaged": damaged,
            "claim_inr": claim_inr,
            "approval_status": approval_status,
            "approver": approver,
            "email_thread_link": email_thread_link,
        }
    )
    return RedirectResponse(url="/sheets", status_code=303)


@mock_app.get("/internal/gmail/sent")
def internal_gmail_sent() -> JSONResponse:
    return JSONResponse(list(state.sent.values()))


@mock_app.get("/internal/sheets/rows")
def internal_sheets_rows() -> JSONResponse:
    return JSONResponse(state.sheet_rows)


class WorkspaceMockServer:
    """In-process background uvicorn server for local Workspace UI tests."""

    def __init__(self, host: str = "127.0.0.1", port: int = 3012) -> None:
        self.host = host
        self.port = port
        self._server: uvicorn.Server | None = None
        self._thread: threading.Thread | None = None

    @property
    def base_url(self) -> str:
        return f"http://{self.host}:{self.port}"

    def start(self) -> None:
        state.reset()
        config = uvicorn.Config(mock_app, host=self.host, port=self.port, log_level="warning")
        self._server = uvicorn.Server(config)
        self._thread = threading.Thread(target=self._server.run, daemon=True)
        self._thread.start()
        deadline = time.time() + 10.0
        while not self._server.started and time.time() < deadline:
            time.sleep(0.05)

    def stop(self) -> None:
        if self._server is not None:
            self._server.should_exit = True
        if self._thread is not None:
            self._thread.join(timeout=5.0)
