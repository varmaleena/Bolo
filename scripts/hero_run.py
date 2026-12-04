"""Run the hero task end to end against a running gateway and print per-step timings.

Usage: python scripts/hero_run.py [--ui v1|v2] [--runs N]
Flow: submit (25 cartons, 3 damaged) -> spoken correction 25 -> 28 -> confirm -> manager approves -> done.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time

import httpx

BASE = os.getenv("BOLO_BASE_URL", "http://127.0.0.1:8000")
TENANT = "demo-warehouse"


def run_once(client: httpx.Client, ui: str) -> dict:
    t0 = time.perf_counter()
    sub = client.post(
        "/api/tasks",
        json={
            "tenant_id": TENANT,
            "utterance_summary": "Sharma Traders ka maal aaya hai, 25 carton, 3 damaged hain",
            "supplier": "Sharma Traders",
            "cartons_received": 25,
            "cartons_damaged": 3,
            "language": "Hinglish",
            "confidence": {"supplier": 0.95},
            "ui_version": ui,
        },
    ).json()
    task_id = sub["task_id"]

    fu = client.post(
        "/api/interpret-followup",
        json={
            "text": "ruko, 25 nahi 28 carton",
            "language": "Hinglish",
            "current": {"supplier": "Sharma Traders", "cartons_received": 25, "cartons_damaged": 3, "po_ref": None},
        },
    ).json()
    read_back = None
    for ch in fu["changes"]:
        read_back = client.post(
            f"/api/tasks/{task_id}/correction",
            json={"tenant_id": TENANT, "field": ch["field"], "new_value": ch["new_value"], "heard_as": fu["heard_as"]},
        ).json()["read_back"]

    t_confirm = time.perf_counter()
    conf = client.post(f"/api/tasks/{task_id}/confirm", json={"tenant_id": TENANT, "decision": "yes", "ui_version": ui}).json()
    pre_s = time.perf_counter() - t_confirm
    steps = [(r["step_id"], r["action"], r["status"], r["path"], r["duration_ms"]) for r in conf.get("results", [])]

    approve_s = 0.0
    final_status = conf.get("status")
    if final_status == "awaiting_approval":
        token = client.post("/api/auth/session", json={"subject": "priya", "role": "manager", "tenant_id": TENANT, "pin": os.getenv("BOLO_MANAGER_PIN")}).json()
        headers = {"Authorization": f"Bearer {token.get('access_token', '')}"}
        t_ap = time.perf_counter()
        dec = client.post(
            f"/api/approvals/{conf['approval']['id']}/decision",
            json={"tenant_id": TENANT, "decision": "approved", "approver": "Priya", "reason": "ok"},
            headers=headers,
        ).json()
        approve_s = time.perf_counter() - t_ap
        final_status = dec.get("status")
        steps += [(r["step_id"], r["action"], r["status"], r["path"], r["duration_ms"]) for r in dec.get("results", [])]

    return {
        "task_id": task_id,
        "correction": fu["changes"],
        "read_back": read_back["sentence"] if read_back else None,
        "final_status": final_status,
        "pre_approval_s": round(pre_s, 1),
        "post_approval_s": round(approve_s, 1),
        "agent_time_s": round(pre_s + approve_s, 1),
        "total_s": round(time.perf_counter() - t0, 1),
        "steps": steps,
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--ui", default="v1", choices=["v1", "v2"])
    ap.add_argument("--runs", type=int, default=1)
    args = ap.parse_args()
    ok = 0
    with httpx.Client(base_url=BASE, timeout=300) as client:
        for i in range(args.runs):
            res = run_once(client, args.ui)
            ok += res["final_status"] == "done"
            print(json.dumps(res, ensure_ascii=False, indent=1))
    print(f"{ok}/{args.runs} runs reached done")
    return 0 if ok == args.runs else 1


if __name__ == "__main__":
    sys.exit(main())
