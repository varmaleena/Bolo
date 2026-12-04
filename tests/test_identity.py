"""Identity boundaries use isolated stores and stub verification, never live OTPs."""
import time
import pytest
from fastapi.testclient import TestClient
from gateway.main import app
from gateway.identity import COOKIE, digest
from agents.firestore_schema import get_store


@pytest.fixture
def secure(monkeypatch):
    monkeypatch.setenv("BOLO_ALLOW_DEMO_DATA", "0")
    monkeypatch.setenv("BOLO_COOKIE_SECURE", "0")
    return TestClient(app, raise_server_exceptions=True)


def account(client, uid="owner", tenant="org-a", role="owner"):
    store = get_store()
    store.set_doc("identity_users", uid, {"uid": uid, "email": uid + "@example.test", "phone": "+919000000001"})
    store.set_doc("tenants", tenant, {"id": tenant, "name": tenant, "city": "", "source": "user_provided"})
    store.set_doc("memberships", f"{tenant}:{uid}", {"id": f"{tenant}:{uid}", "uid": uid, "tenant_id": tenant, "status": "active", "access_role": role, "job_role": "Warehouse Supervisor", "name": uid})
    token = uid + "-session"
    store.set_doc("identity_sessions", digest(token), {"uid": uid, "tenant_id": tenant, "expires_at": time.time() + 3600,"auth_time":time.time(),"created_at":time.time(),"context_version":0})
    client.cookies.set(COOKIE, token)
    return store


def test_closed_without_verified_session(secure):
    assert secure.get("/api/erp").status_code == 401
    assert secure.post("/api/auth/session", json={"subject": "any", "role": "admin"}).status_code == 401
    assert secure.get("/api/identity/config").status_code == 200
    assert secure.get("/api/health").status_code == 200
    from starlette.websockets import WebSocketDisconnect
    with pytest.raises(WebSocketDisconnect) as denied:
        with secure.websocket_connect("/ws/agent"):
            pass
    assert denied.value.code == 1008


def test_logout_survives_identity_provider_outage(secure,monkeypatch):
    store=account(secure)
    from gateway import firebase_accounts
    from fastapi import HTTPException
    def unavailable(*args,**kwargs): raise HTTPException(503,'Unavailable')
    monkeypatch.setattr(firebase_accounts,'firebase_account_status',unavailable)
    assert secure.get('/api/identity/me').status_code==503
    assert secure.post('/api/identity/logout',json={}).status_code==200
    assert store.get_doc('identity_sessions',digest('owner-session'))['revoked']


def test_original_socket_cannot_follow_changed_organization(secure):
    from gateway.identity import connection_identity
    from fastapi import HTTPException
    store=account(secure,'worker',role='employee')
    session=store.get_doc('identity_sessions',digest('worker-session'))
    member=store.get_doc('memberships','org-a:worker')
    scope={'headers':[(b'cookie',b'bolo_session=worker-session')],'state':{'identity':{**session,**member}}}
    assert connection_identity(scope,force=True)['tenant_id']=='org-a'
    store.set_doc('memberships','org-b:worker',{**member,'tenant_id':'org-b'})
    store.update_doc('identity_sessions',digest('worker-session'),{'tenant_id':'org-b','context_version':1})
    with pytest.raises(HTTPException): connection_identity(scope,force=True)


def test_new_entry_tombstone_blocks_old_submission_and_preserves_records(secure):
    store=account(secure,'worker',role='employee')
    store.set_doc('voice_drafts','org-a:worker:old',{'tenant_id':'org-a','current':{'cartons_damaged':3}})
    store.set_doc('erp_receipts','real',{'tenant_id':'org-a','created_by':'worker'})
    assert secure.post('/api/workflows/reset',json={'session_id':'old'}).status_code==200
    assert secure.post('/api/tasks',json={'session_id':'old','utterance_summary':'10 received','cartons_received':10}).status_code==409
    assert store.get_doc('erp_receipts','real') is not None
    response=secure.post('/api/tasks',json={'session_id':'fresh','utterance_summary':'2 damaged','cartons_damaged':2})
    assert response.status_code==200 and response.json()['missing_field']=='cartons_received'
    oversized=secure.post('/api/challan/upload',content=b'',headers={'Content-Type':'multipart/form-data; boundary=x','Content-Length':str(14*1024*1024)})
    assert oversized.status_code==413


def test_organization_is_server_bound(secure):
    store = account(secure)
    store.set_doc("documents", "foreign", {"tenant_id": "org-b", "summary": "private"})
    assert secure.get("/api/erp").json()["documents"] == []
    assert secure.get("/api/erp?tenant_id=org-b").status_code == 403
    assert secure.post("/api/tasks", json={"tenant_id": "org-b"}).status_code == 403
    assert secure.get("/api/tasks/foreign/read_back").status_code == 404
    assert secure.get("/api/orgs/lookup").json()[0]["id"] == "org-a"
    assert len(secure.get("/api/orgs/lookup").json()) == 1
    assert secure.post("/api/auth/session", json={"subject": "any", "role": "admin"}).status_code == 403


def test_employee_cannot_read_other_work_or_admin_data(secure):
    store = account(secure, "worker", role="employee")
    store.set_doc("tasks", "other", {"task_id": "other", "tenant_id": "org-a", "created_by": "someone-else", "runtime": "first_party"})
    for path in ("/api/erp", "/api/audit", "/api/approvals", "/api/identity/employees"):
        assert secure.get(path).status_code == 403
    assert secure.get("/api/tasks").json() == []
    assert secure.get("/api/tasks/other/read_back").status_code == 403
    assert secure.post("/api/identity/invitations", json={"name": "Worker", "contact": "+919000000001"}).status_code == 403


def test_invite_matches_verified_contact_and_is_single_use(secure):
    store = account(secure)
    response = secure.post("/api/identity/invitations", json={"name": "Employee", "contact": "+919000000002", "access_role": "manager", "job_role": "Lorry Unloading"})
    assert response.status_code == 200
    assert response.json()["delivery_status"] == "not_sent"
    token = response.json()["invite_path"].split("invite=")[1]
    # New verified account with no organization.
    store.set_doc("identity_users", "new", {"uid": "new", "phone": "+919000000003"})
    store.set_doc("identity_sessions", digest("new-session"), {"uid": "new", "tenant_id": None, "expires_at": time.time() + 3600,"auth_time":time.time()})
    secure.cookies.set(COOKIE, "new-session")
    assert secure.post("/api/identity/invitations/accept", json={"token": token}).status_code == 403
    store.update_doc("identity_users", "new", {"phone": "+919000000002"})
    assert secure.post("/api/identity/invitations/accept", json={"token": token}).status_code == 200
    assert secure.get("/api/identity/me").json()["tenant_id"] == "org-a"
    assert store.get_doc("memberships", "org-a:new")["access_role"] == "manager"
    assert secure.post("/api/identity/invitations/accept", json={"token": token}).status_code == 400


def test_suspension_revokes_sessions(secure):
    store = account(secure, "employee", role="employee")
    account(secure)
    assert secure.patch("/api/identity/employees/employee", json={"status": "suspended"}).status_code == 200
    secure.cookies.set(COOKIE, "employee-session")
    assert secure.get("/api/erp").status_code == 401
    secure.cookies.set(COOKIE, "owner-session")
    assert secure.patch("/api/identity/employees/owner", json={"status": "suspended"}).status_code == 403


def test_session_expiry_logout_and_csrf(secure):
    store = account(secure)
    assert secure.post("/api/identity/logout", json={}, headers={"Origin": "https://foreign.example"}).status_code == 403
    assert secure.get("/api/identity/me").status_code == 200
    assert secure.post("/api/identity/logout", json={}).status_code == 200
    secure.cookies.set(COOKIE, "owner-session")
    assert secure.get("/api/identity/me").status_code == 401
    account(secure)
    store.update_doc("identity_sessions", digest("owner-session"), {"expires_at": 0})
    assert secure.get("/api/identity/me").status_code == 401


def test_frontend_proxy_origin_is_allowed_but_foreign_origins_are_rejected(secure, monkeypatch):
    account(secure)
    headers = {"Host": "127.0.0.1:8000", "Origin": "http://127.0.0.1:5173"}
    assert secure.post("/api/identity/logout", json={}, headers=headers).status_code == 200
    account(secure)
    for origin in ("http://evil.example:5173", "http://127.0.0.1:9999", "http://127.0.0.1.evil.example:5173", "null"):
        assert secure.post("/api/identity/logout", json={}, headers={**headers, "Origin": origin}).status_code == 403
    monkeypatch.setenv("BOLO_COOKIE_SECURE", "1")
    assert secure.post("/api/identity/logout", json={}, headers=headers).status_code == 403


def test_configured_https_frontend_and_websocket_origins(monkeypatch):
    from gateway.identity import origin_allowed
    monkeypatch.setenv("BOLO_COOKIE_SECURE", "1")
    monkeypatch.setenv("BOLO_PUBLIC_ORIGINS", "https://bolo.example.com")
    assert origin_allowed("https://bolo.example.com", "internal:8080", "http")
    assert origin_allowed("https://bolo.example.com", "bolo.example.com", "wss")
    assert not origin_allowed("http://bolo.example.com", "internal:8080", "http")
    assert not origin_allowed("https://bolo.example.com.evil.test", "internal:8080", "http")


def test_manager_cannot_open_employee_voice_sessions(secure):
    from starlette.websockets import WebSocketDisconnect
    account(secure,"manager",role="manager")
    for path in ("/ws/agent", "/ws/onboarding", "/ws/live-audio"):
        with pytest.raises(WebSocketDisconnect) as denied:
            with secure.websocket_connect(path): pass
        assert denied.value.code==1008


def test_employee_cannot_read_manager_document_queue_or_foreign_pdf(secure):
    store=account(secure,"employee",role="employee")
    store.set_doc('tasks','foreign-pdf',{'task_id':'foreign-pdf','tenant_id':'org-b','created_by':'other'})
    assert secure.get('/api/review-documents').status_code==403
    assert secure.get('/api/tasks/foreign-pdf/document.pdf').status_code==404


def test_verified_login_persists_cookie_and_rejects_invalid_token(secure, monkeypatch):
    for key in ("FIREBASE_WEB_API_KEY", "FIREBASE_AUTH_DOMAIN", "FIREBASE_PROJECT_ID", "FIREBASE_WEB_APP_ID"):
        monkeypatch.setenv(key, "test-only")
    import gateway.identity as identity
    def reject(*args, **kwargs):
        raise ValueError("invalid")
    monkeypatch.setattr(identity, "verify_firebase_token", reject)
    assert secure.post("/api/identity/login", json={"id_token": "x" * 30}).status_code == 401
    monkeypatch.setattr(identity, "verify_firebase_token", lambda *args, **kwargs: {"sub": "verified", "auth_time": time.time(), "phone_number": "+919000000001", "firebase": {"sign_in_provider": "phone"}})
    response = secure.post("/api/identity/login", json={"id_token": "x" * 30, "remember": True})
    assert response.status_code == 200
    cookie = response.headers["set-cookie"].lower()
    assert "httponly" in cookie and "max-age=1209600" in cookie and "samesite=lax" in cookie
    assert secure.get("/api/identity/me").json()["user"]["uid"] == "verified"
    assert "access_token" not in response.json()


def test_manager_only_sees_assigned_team(secure):
    store = account(secure, "assigned", role="employee")
    store.update_doc("memberships", "org-a:assigned", {"manager_uid": "manager"})
    account(secure, "unassigned", role="employee")
    account(secure, "manager", role="manager")
    for uid in ("assigned", "unassigned"):
        store.set_doc("tasks", uid, {"task_id": uid, "tenant_id": "org-a", "created_by": uid, "runtime": "first_party"})
        store.set_doc("documents", uid, {"tenant_id": "org-a", "created_by": uid})
    assert [row["task_id"] for row in secure.get("/api/tasks").json()] == ["assigned"]
    assert len(secure.get("/api/erp").json()["documents"]) == 1
    assert secure.get("/api/tasks/unassigned/read_back").status_code == 403


def test_activity_events_do_not_cross_organization_boundaries(secure):
    import asyncio
    from gateway.main import ws_manager
    store = account(secure, "a", "org-a")
    account(secure, "b", "org-b")
    store.set_doc("tasks", "private", {"tenant_id": "org-a", "created_by": "a"})
    class Socket:
        def __init__(self, uid):
            session=store.get_doc('identity_sessions',digest(uid+'-session'))
            member=store.get_doc('memberships',session['tenant_id']+':'+uid)
            self.scope = {"headers": [(b"cookie", f"{COOKIE}={uid}-session".encode())],'state':{'identity':{**session,**member}}}
            self.events = []
        async def send_json(self, data):
            self.events.append(data)
    a, b = Socket("a"), Socket("b")
    original = ws_manager.connections
    ws_manager.connections = [a, b]
    try:
        asyncio.run(ws_manager.broadcast({"type": "task_status", "task_id": "private"}))
        assert len(a.events) == 1 and b.events == []
        asyncio.run(ws_manager.broadcast({"type": "transcript", "text": "unscoped"}))
        assert len(a.events) == 1 and b.events == []
    finally:
        ws_manager.connections = original
