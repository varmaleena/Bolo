# Identity and organization access

This implementation adds verified employee phone sign-in and Google sign-in for organization owners. The homepage remains public. Customer APIs and voice connections require a revocable Bolo session; demo fixture mode is explicitly isolated with `BOLO_ALLOW_DEMO_DATA=1`.

## First organization

1. Open `/login`, choose Organization, and authenticate with Google.
2. Enter the organization name and your display name. This creates an owner membership with an unpredictable organization ID.
3. Open Organization in the sidebar. Invite employees using their exact international phone number or verified Google email. Assign access, job role, location, and reporting manager.
4. Share the generated invitation link yourself. Creating a link does not send an email, SMS, or WhatsApp message.
5. Employees open the link, verify the invited account, and accept. A link alone cannot grant access to a different phone/email.
6. Employees complete the language-aware voice setup. Their organization and job assignment are fixed by membership, not by the model. Confirmed name and language are saved on the server.

Existing organizations from the earlier unauthenticated prototype are not automatically assigned to a new identity. Migration of existing business records requires an explicit ownership decision; typing an organization name does not claim its records.

## Configuration

The browser SDK requires these **public** Firebase values:

```text
FIREBASE_WEB_API_KEY
FIREBASE_AUTH_DOMAIN
FIREBASE_PROJECT_ID
FIREBASE_WEB_APP_ID
```

Alternatively set `BOLO_FIREBASE_WEB_CONFIG` to a JSON file containing `apiKey`, `authDomain`, `projectId`, and `appId`. For this workstation, public configuration from the existing Firebase web app is in ignored `artifacts/local-run/firebase-web.json`. Do not commit private OAuth secrets, service account keys, or identity tokens. Deployment must supply its own configuration; ignored local artifacts are not deployed.

Enable Google and Phone providers in Firebase Authentication. Authorize the deployed domain. Phone sign-in uses Firebase reCAPTCHA and actual SMS; provider billing, regional policies, quotas, and anti-abuse settings still apply. Google Cloud ADC for Gemini does not authenticate application users.

For a frontend behind a reverse proxy, set `BOLO_PUBLIC_ORIGINS` to a comma-separated list of exact public origins, for example `https://bolo.example.com`. Forwarded Host headers are not trusted as authorization. Local HTTP development (`BOLO_COOKIE_SECURE=0`) permits the Vite origins `http://127.0.0.1:5173` and `http://localhost:5173` when the backend Host is loopback port 8000. Other origins remain blocked, including lookalike domains and unexpected ports.

Cookies default to Secure, HttpOnly, and SameSite=Lax. For **local HTTP development only**, set `BOLO_COOKIE_SECURE=0`; use the default on HTTPS deployments. Cross-origin mutations and WebSocket handshakes are rejected. Firebase tokens are verified server-side and exchanged for random Bolo session credentials; only session hashes are stored. Firebase client identity is kept in memory and cleared after the exchange.

On a remembered personal device, sessions expire after 14 days. Shared-device sessions use a browser-session cookie and expire server-side after 8 hours. Browser session restoration can retain session cookies, so shared-device users must explicitly sign out. Logout revokes the current session. Suspension records a membership revocation timestamp, denying prior sessions even if access is restored later. Open voice connections check session validity on incoming messages; the activity feed checks before sending events. The UI checks session expiry on focus and once per minute.

## Access model

Job roles and access roles are separate. Access roles are employee, manager, administrator, and owner.

- Employees access their own tasks and attachments.
- Managers access their own work and work submitted by employees who report to them.
- Administrators and owners access organization-wide operational records.
- Only administrators/owners manage invitations and employee status. Only owners can invite another administrator. The directory cannot suspend an owner or administrator.
- Every data request is bound to active server-side membership. Client-supplied tenant IDs that disagree with the session are rejected.
- Tasks, attachments, reports, approvals, and activity events are filtered by organization and ownership/team scope. Unknown legacy records without an owner are available only to organization administrators/owners.
- Live session IDs are scoped by organization and user. The old self-issued JWT endpoint, demo execution/reset, unauthenticated image-path analysis, and unauthenticated A2A execution are unavailable in normal runtime.
- Browser drafts are namespaced by user and organization. They are recovery data, not an authorization source.

## Storage and deployment

Local records and sessions persist in SQLite at `artifacts/bolo-live.sqlite3`. Use a durable shared database for multiple instances. In normal runtime, `USE_FIRESTORE=1` now uses synchronous Firestore writes, including session revocation; write-behind caching is restricted to explicit demo mode. Existing deployments using this option should verify Firestore IAM and indexes before rollout. Media also requires private durable storage before cloud deployment. Restarting a process does not seed identities, employee memberships, or ERP records.

## Verification and remaining scope

`tests/test_identity.py` verifies signed-out access denial, organization isolation, employee restrictions, invitation contact binding and replay rejection, session expiry, logout, suspension, cookie flags, and verified-token handling. Token verification is stubbed only inside isolated tests; the runtime has no fake OTP or login bypass.

Actual Google/phone sign-in requires the account holder. No SMS was sent during implementation. Test the complete sign-in, organization creation, employee acceptance, refresh/browser restart, and logout journeys with real accounts before production release.

Receiving workflows now generate manager review PDFs, and managers open a dedicated console without employee voice access. Remaining separate work includes specialized role-specific field schemas, tax invoice issuance, connected email/Workspace/WhatsApp delivery, organization switching UI, invitation cancellation/resending, editing existing assignments, owner transfer/recovery, MFA/enterprise SSO, session/device management, organization lifecycle/billing, identity audit history, external Firebase disable/revocation synchronization, and full production load/security evaluation. See the [workflow audit](workflow-audit-2026-12-02.md).
