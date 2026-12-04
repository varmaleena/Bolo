"""Set up the hackathon demo organization's people and ERP connection, for judges and the demo recording.

No login bypass is added to the application. People sign in through Firebase as usual; this script only:
  1. finds or creates Firebase users for the given phone numbers (use Firebase *test* phone numbers so no SMS is sent),
  2. adds them to an existing organization with the right access and job roles (manager -> supervisor -> driver),
  3. connects the organization to the demo web ERP that Bolo operates through its UI.

Prerequisites (see docs/judge-access.md):
  - The owner signed in with Google once and created the organization in the app.
  - The phone numbers are added in Firebase console -> Authentication -> Sign-in method -> Phone -> Phone numbers for testing.
  - Google Cloud credentials (ADC) with permission to manage Firebase Authentication users.
  - The same store settings the gateway uses (e.g. USE_FIRESTORE=1 for the deployed service; default local SQLite).

Usage:
  python scripts/setup_demo_org.py --org-name "Sharma Logistics" \
      --manager "+916505550101" --supervisor "+916505550102" --driver "+916505550103" \
      [--erp-url http://127.0.0.1:3001] [--location "Hyderabad Dock 1"]
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from agents.firestore_schema import get_store  # noqa: E402


def firebase_project() -> str:
    from gateway.identity import public_config

    config = public_config()
    if not config.get("configured"):
        raise SystemExit("Firebase sign-in is not configured (set FIREBASE_* or BOLO_FIREBASE_WEB_CONFIG).")
    return config["firebase"]["projectId"]


def _session():
    import google.auth
    from google.auth.transport.requests import AuthorizedSession

    credentials, project = google.auth.default(scopes=["https://www.googleapis.com/auth/cloud-platform"])
    session = AuthorizedSession(credentials)
    if project:
        session.headers["x-goog-user-project"] = project
    return session


def find_or_create_phone_user(project: str, phone: str, name: str) -> str:
    base = f"https://identitytoolkit.googleapis.com/v1/projects/{project}"
    with _session() as session:
        found = session.post(f"{base}/accounts:lookup", json={"phoneNumber": [phone]}, timeout=15)
        found.raise_for_status()
        users = found.json().get("users") or []
        if users:
            return users[0]["localId"]
        created = session.post(f"{base}/accounts", json={"phoneNumber": phone, "displayName": name}, timeout=15)
        if created.status_code >= 400:
            raise SystemExit(f"Could not create the Firebase user for {phone}: {created.text[:300]}")
        return created.json()["localId"]


def find_tenant(store, org_name: str | None, tenant_id: str | None) -> dict:
    if tenant_id:
        row = store.get_doc("tenants", tenant_id)
        if not row:
            raise SystemExit(f"Organization {tenant_id} not found. Create it in the app first (owner, Google sign-in).")
        return row
    matches = [t for t in store.query_docs("tenants") if org_name and org_name.casefold() in str(t.get("name", "")).casefold()]
    if len(matches) != 1:
        names = ", ".join(sorted(str(t.get("name")) for t in store.query_docs("tenants"))) or "none"
        raise SystemExit(f"Expected exactly one organization matching '{org_name}', found {len(matches)}. Existing: {names}")
    return matches[0]


def add_member(store, tenant: str, uid: str, *, name: str, phone: str, access_role: str, job_role: str,
               location: str, manager_uid: str | None) -> dict:
    identifier = f"{tenant}:{uid}"
    existing = store.get_doc("memberships", identifier) or {}
    row = {
        **existing,
        "id": identifier, "tenant_id": tenant, "uid": uid, "name": name, "phone": phone, "email": existing.get("email"),
        "access_role": access_role, "job_role": job_role, "location": location, "manager_uid": manager_uid,
        "status": "active", "language": existing.get("language") or "Hinglish", "source": "demo_setup_script",
    }
    store.set_doc("memberships", identifier, row)
    return row


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--org-name")
    ap.add_argument("--tenant-id")
    ap.add_argument("--manager", required=True, help="Manager test phone, E.164 (e.g. +916505550101)")
    ap.add_argument("--supervisor", required=True, help="Warehouse supervisor test phone")
    ap.add_argument("--driver", required=True, help="Driver test phone")
    ap.add_argument("--location", default="Hyderabad Dock 1")
    ap.add_argument("--erp-url", default="http://127.0.0.1:3001", help="Web ERP Bolo should operate (empty to skip)")
    args = ap.parse_args()
    if not (args.org_name or args.tenant_id):
        ap.error("give --org-name or --tenant-id")

    store = get_store()
    tenant = find_tenant(store, args.org_name, args.tenant_id)
    tid = tenant["id"]
    project = firebase_project()

    people = {}
    manager_uid = find_or_create_phone_user(project, args.manager, "Priya")
    people["manager"] = add_member(store, tid, manager_uid, name="Priya", phone=args.manager, access_role="manager",
                                   job_role="Warehouse Supervisor", location=args.location, manager_uid=None)
    supervisor_uid = find_or_create_phone_user(project, args.supervisor, "Ramesh")
    people["supervisor"] = add_member(store, tid, supervisor_uid, name="Ramesh", phone=args.supervisor,
                                      access_role="employee", job_role="Warehouse Supervisor", location=args.location,
                                      manager_uid=manager_uid)
    driver_uid = find_or_create_phone_user(project, args.driver, "Suresh")
    people["driver"] = add_member(store, tid, driver_uid, name="Suresh", phone=args.driver, access_role="employee",
                                  job_role="Driver", location=args.location, manager_uid=manager_uid)

    if args.erp_url:
        store.set_doc("erp_connections", tid, {"tenant_id": tid, "base_url": args.erp_url.rstrip("/"), "enabled": True,
                                               "label": "LegacyERP (demo)", "ui_version": "v1",
                                               "updated_by": "demo_setup_script"})
    if hasattr(store, "flush"):
        store.flush(15)

    print(json.dumps({
        "organization": {"id": tid, "name": tenant.get("name")},
        "people": {k: {"name": v["name"], "phone": v["phone"], "access_role": v["access_role"], "job_role": v["job_role"]}
                   for k, v in people.items()},
        "erp_connection": args.erp_url or None,
        "next": "Sign in at /login -> Employee with each test phone and its fixed code from the Firebase console.",
    }, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
