"""Verified identities, revocable browser sessions, and organization membership.

Normal runtime is closed until Firebase is configured. Legacy fixtures explicitly
opt into BOLO_ALLOW_DEMO_DATA; there is no production bypass or seeded account.
"""
from __future__ import annotations

import hashlib
import json
import os
import secrets
import time
import asyncio
import threading
from contextvars import ContextVar
from http.cookies import SimpleCookie, CookieError
from urllib.parse import parse_qsl, urlencode

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, Field
from google.auth.transport.requests import Request as GoogleRequest
from google.oauth2.id_token import verify_firebase_token
from agents.firestore_schema import get_store
from agents.runtime import demo_data_allowed
from gateway.firebase_accounts import verify_account

router = APIRouter(prefix="/api/identity", tags=["identity"])
COOKIE = "bolo_session"
SLOTS = {"1", "2", "3", "4"}


def session_slot(scope) -> str | None:
    """Which signed-in account this tab panel uses. Several accounts can be signed in on one browser (for the side-by-side
    /demo screen and shared dock devices); each still signs in normally. The slot only picks which session cookie to read."""
    headers = dict(scope.get("headers", []))
    value = headers.get(b"x-bolo-slot", b"").decode()
    if not value:
        from urllib.parse import parse_qsl
        value = dict(parse_qsl(scope.get("query_string", b"").decode())).get("bolo_slot", "")
    return value if value in SLOTS else None


def cookie_name(scope) -> str:
    slot = session_slot(scope)
    headers = dict(scope.get("headers", []))
    query = dict(parse_qsl(scope.get("query_string", b"").decode()))
    if headers.get(b"x-bolo-demo") == b"1" or query.get("bolo_demo") == "1":
        return f"bolo_demo_session_{slot or '3'}"
    return f"{COOKIE}_{slot}" if slot else COOKIE
ROLES = {"employee", "manager", "admin", "owner"}
current_identity = ContextVar("bolo_identity", default=None)
_live_scopes={}
_live_lock=threading.RLock()


def invalidate_connections(uid=None,tenant_id=None,token=None):
    with _live_lock:
        for scope in _live_scopes.values():
            identity=scope.get('state',{}).get('identity',{})
            if uid and identity.get('uid')!=uid: continue
            if tenant_id and identity.get('tenant_id')!=tenant_id: continue
            if token and scope.get('state',{}).get('_session_hash')!=digest(token): continue
            scope['state']['_auth_invalid']=True


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def origin_allowed(origin, host, scheme):
    """Compare complete origins, with explicit allowances for frontend proxies.

    Never trust client-supplied Forwarded/X-Forwarded-Host headers here.
    """
    from urllib.parse import urlsplit
    def canonical(value):
        try:
            parsed = urlsplit(value)
            if parsed.scheme not in {"http", "https"} or not parsed.hostname or parsed.username or parsed.password or parsed.path not in {"", "/"} or parsed.query or parsed.fragment:
                return None
            return (parsed.scheme, parsed.hostname.lower(), parsed.port or (443 if parsed.scheme == "https" else 80))
        except ValueError:
            return None
    source = canonical(origin)
    if not source:
        return False
    scheme = {"ws": "http", "wss": "https"}.get(scheme, scheme)
    allowed = {canonical(f"{scheme}://{host}")}
    allowed.update(canonical(value.strip()) for value in os.getenv("BOLO_PUBLIC_ORIGINS", "").split(",") if value.strip())
    # Vite forwards the frontend's Host as the API target's Host. This exception
    # is limited to local HTTP development and the two local frontend origins.
    if os.getenv("BOLO_COOKIE_SECURE", "1") == "0" and canonical(f"http://{host}") in {
        ("http", "127.0.0.1", 8000), ("http", "localhost", 8000),
    }:
        allowed.update({("http", "127.0.0.1", 5173), ("http", "localhost", 5173)})
    return source in allowed


def public_config():
    from pathlib import Path
    configured_path = os.getenv("BOLO_FIREBASE_WEB_CONFIG")
    public_file = Path(configured_path) if configured_path else Path(__file__).resolve().parents[1] / "artifacts/local-run/firebase-web.json"
    try:
        saved = json.loads(public_file.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        saved = {}
    config = {key: os.getenv(env, "") for key, env in {
        "apiKey": "FIREBASE_WEB_API_KEY", "authDomain": "FIREBASE_AUTH_DOMAIN",
        "projectId": "FIREBASE_PROJECT_ID", "appId": "FIREBASE_WEB_APP_ID",
    }.items()}
    config = {key: value or saved.get(key, "") for key, value in config.items()}
    return {"enabled": not demo_data_allowed(), "configured": all(config.values()), "firebase": config}


def session_from_scope(scope):
    headers = dict(scope.get("headers", []))
    cookies = SimpleCookie()
    try:
        cookies.load(headers.get(b"cookie", b"").decode())
        value = cookies[cookie_name(scope)].value
    except (KeyError, ValueError, CookieError):
        raise HTTPException(401, "Sign in to continue")
    session = get_store().get_doc("identity_sessions", digest(value))
    if not session or session.get("revoked") or session["expires_at"] <= time.time():
        raise HTTPException(401, "Your session expired. Sign in again.")
    if session.get('demo_sandbox'):
        workspace = get_store().get_doc('tenants', session.get('tenant_id')) or {}
        if os.getenv('BOLO_PUBLIC_DEMO','0') != '1' or not cookie_name(scope).startswith('bolo_demo_session_') or not workspace.get('demo_sandbox') or workspace.get('expires_at',0) <= time.time():
            raise HTTPException(401, 'Demo session expired')
    else:
        verify_account(session['uid'],session.get('auth_time'))
    if session.get("tenant_id"):
        row = get_store().get_doc("memberships", f"{session['tenant_id']}:{session['uid']}") or {}
        if row.get("sessions_revoked_at", 0) > session.get("created_at", 0):
            raise HTTPException(401, "Your session was revoked. Sign in again.")
    return session


def membership(session):
    row = get_store().get_doc("memberships", f"{session['tenant_id']}:{session['uid']}") if session.get("tenant_id") else None
    if not row or row.get("status") != "active":
        raise HTTPException(403, "Active organization membership required")
    return row


def connection_identity(scope,force=False):
    state=scope.get('state',{})
    if state.get('_auth_invalid'): raise HTTPException(403,'Your workspace access changed. Reconnect to continue.')
    cached=state.get('_auth_cache')
    if not force and cached and cached[0]>time.monotonic() and cached[1].get('expires_at',0)>time.time(): return cached[1]
    session=session_from_scope(scope)
    member=membership(session)
    original=scope.get('state',{}).get('identity')
    current={**session,**member}
    if not original or any(original.get(key)!=current.get(key) for key in ('uid','tenant_id','access_role','job_role','context_version')):
        raise HTTPException(403,'Your workspace access changed. Reconnect to continue.')
    state['_auth_cache']=(time.monotonic()+1,current)
    return current


def can_access_record(identity, row):
    if identity["access_role"] in {"owner", "admin"}:
        return True
    owner = row.get("created_by")
    if not owner and row.get("task_id"):
        owner = (get_store().get_doc("tasks", row["task_id"]) or {}).get("created_by")
    if owner == identity["uid"]:
        return True
    if identity["access_role"] == "manager" and owner:
        employee = get_store().get_doc("memberships", f"{identity['tenant_id']}:{owner}") or {}
        return employee.get("manager_uid") == identity["uid"]
    return False


def scoped_rows(rows):
    identity = current_identity.get()
    return [row for row in rows if can_access_record(identity, row)] if identity else rows


def person(request):
    return session_from_scope(request.scope)


def administrator(request):
    session = person(request)
    member = membership(session)
    if member["access_role"] not in {"owner", "admin"}:
        raise HTTPException(403, "Organization administrator access required")
    return session, member


def update_session(request, data):
    cookies = request.cookies
    get_store().update_doc("identity_sessions", digest(cookies[cookie_name(request.scope)]), data)


@router.get("/config")
def config():
    return public_config()


@router.get("/job-roles")
def job_roles(request: Request):
    person(request)
    import yaml
    from pathlib import Path
    return list(yaml.safe_load((Path(__file__).resolve().parents[1] / "config/roles.yaml").read_text(encoding="utf-8"))["roles"])


class Login(BaseModel):
    id_token: str = Field(min_length=20, max_length=12000)
    remember: bool = True


@router.post("/login")
def login(data: Login, response: Response, request: Request):
    if not public_config()["configured"]:
        raise HTTPException(503, "Phone and Google sign-in have not been configured")
    try:
        claims = verify_firebase_token(data.id_token, GoogleRequest(), audience=public_config()["firebase"]["projectId"])
    except Exception:
        raise HTTPException(401, "Sign-in verification failed")
    # Only recently authenticated accounts may create a fresh long-lived session.
    if time.time() - claims.get("auth_time", 0) > 300:
        raise HTTPException(401, "Please authenticate again")
    provider = claims.get("firebase", {}).get("sign_in_provider")
    if provider not in {"phone", "google.com"}:
        raise HTTPException(403, "Use verified phone or Google sign-in")
    uid = claims["sub"]
    verify_account(uid,claims.get('auth_time'),force=True)
    profile = {"uid": uid, "name": claims.get("name", ""), "phone": claims.get("phone_number"),
               "email": claims.get("email") if claims.get("email_verified") else None}
    get_store().set_doc("identity_users", uid, profile)
    memberships = get_store().query_docs("memberships", {"uid": uid, "status": "active"})
    token = secrets.token_urlsafe(48)
    ttl = 14 * 86400 if data.remember else 8 * 3600
    get_store().set_doc("identity_sessions", digest(token), {
        "uid": uid, "tenant_id": memberships[0]["tenant_id"] if len(memberships) == 1 else None,
        "created_at": time.time(), "expires_at": time.time() + ttl, "revoked": False,
        "auth_time":claims['auth_time'],"context_version":0,"remember_device":data.remember,
    })
    response.set_cookie(cookie_name(request.scope), token, max_age=ttl if data.remember else None,
                        httponly=True, secure=os.getenv("BOLO_COOKIE_SECURE", "1") != "0", samesite="lax", path="/")
    return {"authenticated": True}


@router.get("/me")
def me(request: Request):
    session = person(request)
    profile = get_store().get_doc("identity_users", session["uid"])
    rows = get_store().query_docs("memberships", {"uid": session["uid"], "status": "active"})
    return {"user": profile, "memberships": rows, "tenant_id": session.get("tenant_id"),"remember_device":session.get('remember_device',False),
            "organization": get_store().get_doc("tenants", session["tenant_id"]) if session.get("tenant_id") else None}


@router.post("/logout")
def logout(request: Request, response: Response):
    token=request.cookies.get(cookie_name(request.scope))
    if token and get_store().get_doc('identity_sessions',digest(token)):
        get_store().update_doc('identity_sessions',digest(token),{'revoked':True})
        invalidate_connections(token=token)
    response.delete_cookie(cookie_name(request.scope), path="/")
    return {"signed_out": True}


class Organization(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    display_name: str = Field(min_length=1, max_length=120)


@router.post("/organizations")
def create_organization(data: Organization, request: Request):
    session = person(request)
    user = get_store().get_doc("identity_users", session["uid"])
    if not user.get("email"):
        raise HTTPException(403, "Use verified Google sign-in to create an organization")
    tenant = "org-" + secrets.token_hex(12)
    org = {"id": tenant, "name": data.name.strip(), "city": "", "source": "user_provided", "created_by": session["uid"]}
    get_store().set_doc("tenants", tenant, org)
    get_store().set_doc("memberships", f"{tenant}:{session['uid']}", {
        "id": f"{tenant}:{session['uid']}", "tenant_id": tenant, "uid": session["uid"],
        "name": data.display_name.strip(), "access_role": "owner", "job_role": "Warehouse Supervisor",
        "status": "active", "language": "English", "phone": user.get("phone"), "email": user.get("email"),
    })
    update_session(request, {"tenant_id": tenant})
    return org


class Switch(BaseModel):
    tenant_id: str


@router.post("/organization")
def switch_organization(data: Switch, request: Request):
    session = person(request)
    membership({**session, "tenant_id": data.tenant_id})
    updated=get_store().conditional_update('identity_sessions',digest(request.cookies[cookie_name(request.scope)]),{'tenant_id':session.get('tenant_id'),'context_version':session.get('context_version')},{'tenant_id':data.tenant_id,'context_version':session.get('context_version',0)+1})
    if updated is None: raise HTTPException(409,'Your workspace changed. Refresh and try again.')
    invalidate_connections(token=request.cookies[cookie_name(request.scope)])
    return {"tenant_id": data.tenant_id}


class Profile(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    language: str


@router.patch("/profile")
def save_profile(data: Profile, request: Request):
    session = person(request)
    membership(session)
    if data.language not in {"English", "Hinglish", "हिंदी", "తెలుగు", "தமிழ்"}:
        raise HTTPException(422, "Unsupported language")
    get_store().update_doc("memberships", f"{session['tenant_id']}:{session['uid']}", {"name": data.name.strip(), "language": data.language})
    return {"saved": True}


@router.get("/employees")
def employees(request: Request):
    session, _ = administrator(request)
    store = get_store()
    invitations = store.query_docs("invitations", {"tenant_id": session["tenant_id"], "status": "pending"})
    return {"employees": store.query_docs("memberships", {"tenant_id": session["tenant_id"]}),
            "invitations": [{k: v for k, v in row.items() if k != "token_hash"} for row in invitations]}


class Invitation(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    contact: str = Field(min_length=5, max_length=254)
    access_role: str = "employee"
    job_role: str = "Warehouse Supervisor"
    location: str = Field(default="", max_length=160)
    manager_uid: str | None = None


@router.post("/invitations")
def invite(data: Invitation, request: Request):
    session, caller = administrator(request)
    if data.access_role not in {"employee", "manager", "admin"} or (data.access_role == "admin" and caller["access_role"] != "owner"):
        raise HTTPException(403, "This access level cannot be assigned")
    import re
    import yaml
    from pathlib import Path
    roles = yaml.safe_load((Path(__file__).resolve().parents[1] / "config/roles.yaml").read_text(encoding="utf-8"))["roles"]
    if data.job_role not in roles:
        raise HTTPException(422, "Choose a supported job role")
    contact = data.contact.strip().lower()
    if "@" not in contact:
        # India is the default country: 98765 43210, 098765 43210 and 91 98765 43210 all mean +919876543210.
        digits = re.sub(r"[\s\-()]", "", contact)
        if not digits.startswith("+"):
            digits = digits[1:] if len(digits) == 11 and digits.startswith("0") else digits
            digits = "+91" + digits if len(digits) == 10 else "+" + digits
        contact = digits
    if not re.fullmatch(r"\+[1-9]\d{7,14}", contact) and not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", contact):
        raise HTTPException(422, "Enter a phone number with country code or a valid email")
    if data.manager_uid:
        manager = get_store().get_doc("memberships", f"{session['tenant_id']}:{data.manager_uid}")
        if not manager or manager.get("status") != "active" or manager["access_role"] not in {"manager", "admin", "owner"}:
            raise HTTPException(422, "Select an active manager in this organization")
    token = secrets.token_urlsafe(32)
    identifier = secrets.token_hex(16)
    row = {**data.model_dump(), "contact": contact, "id": identifier, "tenant_id": session["tenant_id"],
           "token_hash": digest(token), "status": "pending", "expires_at": time.time() + 7 * 86400}
    get_store().set_doc("invitations", identifier, row)
    return {"id": identifier, "invite_path": "/login?invite=" + token, "delivery_status": "not_sent"}


class Accept(BaseModel):
    token: str = Field(min_length=20, max_length=200)


@router.post("/invitations/accept")
def accept(data: Accept, request: Request):
    session = person(request)
    store = get_store()
    rows = store.query_docs("invitations", {"token_hash": digest(data.token)})
    if not rows or rows[0]["status"] != "pending" or rows[0]["expires_at"] <= time.time():
        raise HTTPException(400, "Invitation is invalid or expired")
    row = rows[0]
    user = store.get_doc("identity_users", session["uid"])
    if row["contact"] not in {user.get("phone"), (user.get("email") or "").lower()}:
        raise HTTPException(403, "Sign in using the phone or email invited by your organization")
    identifier = f"{row['tenant_id']}:{session['uid']}"
    if store.get_doc("memberships", identifier):
        raise HTTPException(409, "An organization membership already exists. Contact your administrator.")
    member = {k: row.get(k) for k in ("tenant_id", "name", "access_role", "job_role", "location", "manager_uid")}
    store.set_doc("memberships", identifier, {**member, "id": identifier, "uid": session["uid"], "status": "active", "language": "English", "phone": user.get("phone"), "email": user.get("email")})
    store.update_doc("invitations", row["id"], {"status": "accepted", "accepted_by": session["uid"]})
    update_session(request, {"tenant_id": row["tenant_id"]})
    return {"accepted": True}


class EmployeeStatus(BaseModel):
    status: str


@router.patch("/employees/{uid}")
def employee_status(uid: str, data: EmployeeStatus, request: Request):
    session, _ = administrator(request)
    identifier = f"{session['tenant_id']}:{uid}"
    row = get_store().get_doc("memberships", identifier)
    if not row:
        raise HTTPException(404, "Employee not found")
    if row["access_role"] in {"owner", "admin"} or uid == session["uid"]:
        raise HTTPException(403, "Administrator accounts cannot be changed here")
    if data.status not in {"active", "suspended"}:
        raise HTTPException(422, "Choose active or suspended")
    get_store().update_doc("memberships", identifier, {"status": data.status, **({"sessions_revoked_at": time.time()} if data.status == "suspended" else {})})
    if data.status=='suspended': invalidate_connections(uid=uid,tenant_id=session['tenant_id'])
    return {"status": data.status}


class IdentityBoundary:
    """Fail closed, bind requests to membership, and reject cross-tenant objects.

    Unmigrated legacy execution endpoints are deliberately unavailable in real mode.
    """
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        path = scope.get("path", "")
        if demo_data_allowed() or scope["type"] not in {"http", "websocket"} or not path.startswith(("/api/", "/ws/", "/a2a")):
            return await self.app(scope, receive, send)
        public = {"/api/demo-sandbox", "/api/identity/config", "/api/identity/login", "/api/identity/logout", "/api/health", "/healthz", "/api/webhooks/whatsapp"}
        identity_context = None
        slot=None;heartbeat=None;slot_uid=None
        try:
            headers = dict(scope.get("headers", []))
            if scope["type"] == "websocket" or scope.get("method") not in {"GET", "HEAD", "OPTIONS"}:
                origin = headers.get(b"origin", b"").decode()
                host = headers.get(b"host", b"").decode()
                if origin and not origin_allowed(origin, host, scope.get("scheme", "http")):
                    raise HTTPException(403, "Cross-origin requests are not allowed")
                if headers.get(b"sec-fetch-site") == b"cross-site":
                    raise HTTPException(403, "Cross-site requests are not allowed")
            if path in public:
                if path=='/api/identity/login':
                    from gateway.limits import client_address, consume
                    consume(client_address(scope),'login',20,300)
                return await self.app(scope, receive, send)
            session = await asyncio.to_thread(session_from_scope,scope)
            if session.get('demo_sandbox'):
                if path.startswith('/api/identity/') and path not in {'/api/identity/me','/api/identity/profile','/api/identity/logout'}:
                    raise HTTPException(403, 'Demo accounts cannot manage real identities or organizations')
                if path.startswith(('/api/settings/', '/api/webhooks/', '/a2a')) or path.startswith('/api/erp-connection') and scope.get('method') not in {'GET','HEAD'}:
                    raise HTTPException(403, 'External integrations and issued invoices are unavailable in the public demo')
            if path.startswith("/api/identity/"):
                if scope.get('method') in {'POST','PATCH','PUT'} and path!='/api/identity/logout':
                    from gateway.limits import consume
                    consume(session['uid'],path,10 if path=='/api/identity/organizations' else 60,3600 if path=='/api/identity/organizations' else 60)
                return await self.app(scope, receive, send)
            member = await asyncio.to_thread(membership,session)
            tenant = member["tenant_id"]
            scope.setdefault("state", {})["identity"] = {**session, **member}
            identity_context = current_identity.set(scope["state"]["identity"])
            query = dict(parse_qsl(scope.get("query_string", b"").decode()))
            if query.get("tenant_id") and query["tenant_id"] != tenant and path != "/ws/onboarding":
                raise HTTPException(403, "Organization access denied")
            query["tenant_id"] = tenant
            query["worker"] = member["name"]
            if path == "/api/role-config":
                query["role"] = member["job_role"]
            prefix = tenant + ":" + session["uid"] + ":"
            if "session_id" in query and path != "/ws/onboarding":
                query["session_id"] = prefix + query["session_id"]
            scope["query_string"] = urlencode(query).encode()
            privileged = member["access_role"] in {"manager", "admin", "owner"}
            if privileged and path in {"/ws/agent", "/ws/onboarding", "/ws/live-audio"}:
                raise HTTPException(403, "Use the manager workspace to review employee deliveries")
            if (path.startswith(("/api/approvals", "/api/insights", "/api/erp", "/api/audit", "/api/review-documents")) or path == "/ws/voice") and not privileged:
                raise HTTPException(403, "Manager access required")
            if path.startswith(("/a2a", "/api/auth/session", "/api/execute", "/api/demo")) or path == "/api/challan":
                raise HTTPException(403, "Legacy endpoint unavailable. Use your verified organization session.")
            if scope['type']=='http' and scope.get('method')=='POST' and path in {'/api/images/analyze','/api/challan/upload','/api/damage/upload','/api/transcribe','/api/parse-utterance','/api/speak','/api/tasks','/api/workflows/reset'}:
                from gateway.limits import consume
                consume(session['uid'],path,20 if 'upload' in path or 'analyze' in path else 60)
            store = get_store()
            parts = path.strip("/").split("/")
            if len(parts) >= 3 and parts[1] in {"tasks", "approvals"}:
                row = store.get_doc(parts[1], parts[2])
                if not row or row.get("tenant_id") != tenant:
                    raise HTTPException(404, "Record not found")
                if not can_access_record({**session, **member}, row):
                    raise HTTPException(403, "This record is outside your assigned team")
            if path.startswith(("/api/uploads/", "/api/screenshots/")):
                # Old unowned screenshots are never exposed to customer sessions.
                name = path.strip('/').split('/')[2] if path.startswith('/api/uploads/') else path.rsplit("/", 1)[-1]
                documents = store.query_docs("documents", {"tenant_id": tenant})
                step_task = store.get_doc("tasks", name.split("_", 1)[0]) if path.startswith("/api/screenshots/") and name.startswith("task-") else None
                if step_task and step_task.get("tenant_id") == tenant and can_access_record({**session, **member}, step_task):
                    pass  # browser screenshots of this organization's own delivery steps (e.g. the company-ERP entry)
                elif not any(str(row.get("image_url", "")).split("?")[0].endswith("/" + name) and can_access_record({**session, **member}, row) for row in documents):
                    raise HTTPException(404, "Attachment not found")
            if scope['type']=='http' and 'multipart/form-data' in headers.get(b'content-type',b'').decode():
                maximum=(9 if path=='/api/transcribe' else 13)*1024*1024
                try: declared=int(headers.get(b'content-length',b'0'))
                except ValueError: raise HTTPException(400,'Invalid content length')
                if declared>maximum: raise HTTPException(413,'Upload too large')
                upload_receive=receive
                uploaded=0
                async def bounded_receive():
                    nonlocal uploaded
                    event=await upload_receive()
                    uploaded+=len(event.get('body',b''))
                    if uploaded>maximum: raise HTTPException(413,'Upload too large')
                    return event
                receive=bounded_receive
            if scope["type"] == "http" and "application/json" in headers.get(b"content-type", b"").decode():
                body = bytearray()
                while True:
                    event = await receive()
                    if event["type"] == "http.disconnect":
                        return
                    body.extend(event.get("body", b""))
                    if len(body) > 1024 * 1024:
                        raise HTTPException(413, "Request too large")
                    if not event.get("more_body"):
                        break
                try:
                    data = json.loads(body) if body else {}
                except ValueError:
                    raise HTTPException(400, "Invalid JSON")
                if not isinstance(data, dict):
                    raise HTTPException(400, "Expected an object")
                if data.get("tenant_id") and data["tenant_id"] != tenant:
                    raise HTTPException(403, "Organization access denied")
                data["tenant_id"] = tenant
                data["session_id"] = prefix + str(data.get("session_id", "default"))
                if "approver" in data:
                    data["approver"] = member["name"]
                if "role" in data:
                    data["role"] = member["job_role"]
                payload = json.dumps(data).encode()
                scope["headers"] = [(k, v) for k, v in scope["headers"] if k != b"content-length"] + [(b"content-length", str(len(payload)).encode())]
                used = False
                original_receive = receive
                async def replay():
                    nonlocal used
                    if not used:
                        used = True
                        return {"type": "http.request", "body": payload}
                    return await original_receive()
                receive = replay
            if scope["type"] == "websocket":
                from gateway.limits import live_slot
                slot_uid=session['uid'] if path in {'/ws/agent','/ws/onboarding','/ws/live-audio'} else None
                slot=live_slot(slot_uid) if slot_uid else None
                cookies=SimpleCookie();cookies.load(headers.get(b'cookie',b'').decode())
                scope['state']['_session_hash']=digest(cookies[cookie_name(scope)].value)
                with _live_lock: _live_scopes[id(scope)]=scope
                async def keep_slot():
                    while True:
                        await asyncio.sleep(20)
                        try:
                            await asyncio.to_thread(connection_identity,scope)
                            if slot_uid: await asyncio.to_thread(live_slot,slot_uid,slot)
                        except Exception:
                            try: await send({'type':'websocket.close','code':1008,'reason':'Your access changed or connection expired.'})
                            except Exception: pass
                            return
                heartbeat=asyncio.create_task(keep_slot())
                original_ws_receive = receive
                async def guarded_receive():
                    event = await original_ws_receive()
                    if event["type"] == "websocket.receive":
                        try:
                            await asyncio.to_thread(connection_identity,scope)
                        except HTTPException:
                            await send({"type": "websocket.close", "code": 1008, "reason": "Session ended"})
                            return {"type": "websocket.disconnect", "code": 1008}
                    return event
                receive = guarded_receive
            await self.app(scope, receive, send)
        except HTTPException as exc:
            if scope["type"] == "websocket":
                await send({"type": "websocket.close", "code": 1008, "reason": str(exc.detail)})
            else:
                from starlette.responses import JSONResponse
                await JSONResponse({"detail": exc.detail}, status_code=exc.status_code,headers=exc.headers)(scope, receive, send)
        finally:
            if scope['type']=='websocket':
                with _live_lock: _live_scopes.pop(id(scope),None)
            if heartbeat:
                heartbeat.cancel();await asyncio.gather(heartbeat,return_exceptions=True)
            if slot:
                try:
                    from gateway.limits import live_slot
                    await asyncio.to_thread(live_slot,slot_uid,slot,True)
                except Exception: pass
            if identity_context is not None:
                current_identity.reset(identity_context)
