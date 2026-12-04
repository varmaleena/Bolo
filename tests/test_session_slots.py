"""Several accounts signed in on one browser (the /demo screen): each panel's slot reads only its own session."""
import time

from test_identity import account, secure  # noqa: F401  (fixture)
from gateway.identity import COOKIE, digest
from agents.firestore_schema import get_store


def test_each_slot_is_its_own_signed_in_person(secure):
    account(secure)  # owner of org-a in the default slot
    store = get_store()
    store.set_doc("memberships", "org-a:driver", {"id": "org-a:driver", "uid": "driver", "tenant_id": "org-a", "status": "active",
                                                  "access_role": "employee", "job_role": "Driver", "name": "Suresh"})
    store.set_doc("identity_users", "driver", {"uid": "driver", "phone": "+916505550103"})
    store.set_doc("identity_sessions", digest("driver-slot"), {"uid": "driver", "tenant_id": "org-a", "expires_at": time.time() + 600,
                                                               "auth_time": time.time(), "created_at": time.time(), "context_version": 0})
    secure.cookies.set(f"{COOKIE}_1", "driver-slot")
    assert secure.get("/api/identity/me").json()["user"]["uid"] == "owner"
    assert secure.get("/api/identity/me", headers={"X-Bolo-Slot": "1"}).json()["user"]["uid"] == "driver"
    assert secure.get("/api/identity/me?bolo_slot=1").json()["user"]["uid"] == "driver"  # images and PDF links
    assert secure.get("/api/identity/me", headers={"X-Bolo-Slot": "2"}).status_code == 401  # nobody signed in there
    assert secure.get("/api/identity/me", headers={"X-Bolo-Slot": "9"}).json()["user"]["uid"] == "owner"  # unknown slot = default
    secure.post("/api/identity/logout", json={}, headers={"X-Bolo-Slot": "1"})
    assert secure.get("/api/identity/me", headers={"X-Bolo-Slot": "1"}).status_code == 401
    assert secure.get("/api/identity/me").json()["user"]["uid"] == "owner"  # signing out one panel keeps the others
