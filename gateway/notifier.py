"""Notification service with Web Push adapter and reminder/escalation timers (SPEC.md section 14.2 & 15)."""

from __future__ import annotations

import asyncio
import uuid
from datetime import datetime, timezone
from typing import Any, Callable

from agents.firestore_schema import Collections, InMemoryFirestoreStore, get_store
from executor.audit import write_audit_event


class NotificationAdapter:
    """Interface for notification delivery channels."""

    async def send(self, *, recipient: str, title: str, body: str, data: dict[str, Any]) -> dict[str, Any]:
        raise NotImplementedError


class WebPushAdapter(NotificationAdapter):
    """Web Push adapter that pushes to connected WebSocket/push subscribers."""

    def __init__(self, broadcaster: Callable[[dict[str, Any]], Any] | None = None) -> None:
        self.broadcaster = broadcaster

    async def send(self, *, recipient: str, title: str, body: str, data: dict[str, Any]) -> dict[str, Any]:
        payload = {
            "type": "notification",
            "channel": "web_push",
            "recipient": recipient,
            "title": title,
            "body": body,
            "data": data,
            "ts": datetime.now(timezone.utc).isoformat(),
        }
        if self.broadcaster is not None:
            res = self.broadcaster(payload)
            if asyncio.iscoroutine(res):
                await res
        return payload


class WhatsAppCloudAdapter(NotificationAdapter):
    """WhatsApp Business Cloud API adapter with interactive Approve/Reject buttons."""

    def __init__(self, *, token: str | None = None, phone_number_id: str | None = None) -> None:
        import os

        self.token = token or os.getenv("WHATSAPP_TOKEN")
        self.phone_number_id = phone_number_id or os.getenv("WHATSAPP_PHONE_ID")

    async def send(self, *, recipient: str, title: str, body: str, data: dict[str, Any]) -> dict[str, Any]:
        payload = {
            "messaging_product": "whatsapp",
            "to": recipient,
            "type": "interactive",
            "interactive": {
                "type": "button",
                "header": {"type": "text", "text": title[:60]},
                "body": {"text": body[:1024]},
                "action": {
                    "buttons": [
                        {"type": "reply", "reply": {"id": f"approve:{data.get('approval_id','')}", "title": "Approve"}},
                        {"type": "reply", "reply": {"id": f"reject:{data.get('approval_id','')}", "title": "Reject"}},
                    ]
                },
            },
        }
        if self.token and self.phone_number_id:
            import httpx

            url = f"https://graph.facebook.com/v20.0/{self.phone_number_id}/messages"
            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.post(
                    url,
                    headers={"Authorization": f"Bearer {self.token}"},
                    json=payload,
                )
                return {"channel": "whatsapp_live", "status_code": resp.status_code, "response": resp.json()}
        return {"channel": "whatsapp_simulated", "payload": payload}


class FCMPushAdapter(NotificationAdapter):
    """Firebase Cloud Messaging HTTP v1 adapter using ADC."""

    def __init__(self, project_id: str | None = None) -> None:
        import os

        self.project_id = project_id or os.getenv("FCM_PROJECT_ID")

    async def send(self, *, recipient: str, title: str, body: str, data: dict[str, Any]) -> dict[str, Any]:
        if self.project_id:
            import google.auth
            import google.auth.transport.requests
            import httpx

            creds, _ = google.auth.default(scopes=["https://www.googleapis.com/auth/firebase.messaging"])
            creds.refresh(google.auth.transport.requests.Request())
            url = f"https://fcm.googleapis.com/v1/projects/{self.project_id}/messages:send"
            msg = {
                "message": {
                    "topic": recipient,
                    "notification": {"title": title, "body": body},
                    "data": {k: str(v) for k, v in data.items()},
                }
            }
            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.post(
                    url,
                    headers={"Authorization": f"Bearer {creds.token}"},
                    json=msg,
                )
                return {"channel": "fcm_live", "status_code": resp.status_code}
        return {"channel": "fcm_simulated", "recipient": recipient, "title": title, "body": body}


class NotificationService:
    """Manages push delivery, 10-min reminder, and 30-min escalation timers (configurable for tests)."""

    def __init__(
        self,
        *,
        adapter: NotificationAdapter | None = None,
        store: InMemoryFirestoreStore | None = None,
    ) -> None:
        self.adapter = adapter or WebPushAdapter()
        self.store = store or get_store()
        self._timers: dict[str, list[asyncio.Task[Any]]] = {}

    async def notify(
        self,
        *,
        tenant_id: str,
        task_id: str,
        recipient: str,
        title: str,
        body: str,
        data: dict[str, Any] | None = None,
        event_name: str = "notification.sent",
    ) -> dict[str, Any]:
        notif_id = f"ntf-{uuid.uuid4().hex[:10]}"
        payload = await self.adapter.send(
            recipient=recipient,
            title=title,
            body=body,
            data={"notification_id": notif_id, "task_id": task_id, **(data or {})},
        )
        doc = {
            "id": notif_id,
            "tenant_id": tenant_id,
            "task_id": task_id,
            "recipient": recipient,
            "channel": "web_push",
            "title": title,
            "body": body,
            "status": "sent",
            "sent_at": datetime.now(timezone.utc).isoformat(),
            "acked_at": None,
        }
        self.store.set_doc(Collections.NOTIFICATIONS, notif_id, doc)
        write_audit_event(
            tenant_id=tenant_id,
            task_id=task_id,
            actor="agent",
            event=event_name,
            after={"notification_id": notif_id, "recipient": recipient, "title": title},
            store=self.store,
        )
        return payload

    def schedule_approval_timers(
        self,
        *,
        tenant_id: str,
        task_id: str,
        approval_id: str,
        reminder_delay_s: float = 600.0,
        escalation_delay_s: float = 1800.0,
    ) -> None:
        """Schedule reminder (10 min default) and escalation (30 min default) if approval stays pending."""
        self.cancel_approval_timers(approval_id)

        async def _reminder() -> None:
            await asyncio.sleep(reminder_delay_s)
            apr = self.store.get_doc(Collections.APPROVALS, approval_id)
            if apr and apr.get("status") == "pending":
                await self.notify(
                    tenant_id=tenant_id,
                    task_id=task_id,
                    recipient="manager",
                    title="Reminder: Approval Pending",
                    body=f"Task {task_id} is still awaiting your approval.",
                    data={"approval_id": approval_id, "kind": "reminder"},
                    event_name="notification.reminder",
                )

        async def _escalate() -> None:
            await asyncio.sleep(escalation_delay_s)
            apr = self.store.get_doc(Collections.APPROVALS, approval_id)
            if apr and apr.get("status") == "pending":
                await self.notify(
                    tenant_id=tenant_id,
                    task_id=task_id,
                    recipient="backup_approver",
                    title="Escalation: Unanswered Approval",
                    body=f"Task {task_id} escalated after timeout; worker notified.",
                    data={"approval_id": approval_id, "kind": "escalation"},
                    event_name="notification.escalation",
                )

        self._timers[approval_id] = [
            asyncio.create_task(_reminder()),
            asyncio.create_task(_escalate()),
        ]

    def cancel_approval_timers(self, approval_id: str) -> None:
        for t in self._timers.pop(approval_id, []):
            if not t.done():
                t.cancel()
