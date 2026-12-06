# Single-origin architecture and challenge alignment

## Runtime

One browser origin serves the homepage, authenticated application, isolated public demo, API, protected media, WebSockets and ERP view. FastAPI owns the private Node ERP process on loopback. It is not a second public website. The gateway proxies authorized read-only ERP screens and signs into the private service without another customer-facing login page.

Set `BOLO_INTERNAL_ERP=1` to run the private ERP and `BOLO_PUBLIC_DEMO=1` to enable anonymous demo workspaces. Demo mode does not enable `BOLO_ALLOW_DEMO_DATA`; that fixture flag remains off. Each role has its own server-issued, expiring HttpOnly cookie namespace, separate from customer sessions. Every demo starts with an empty tenant and empty ERP database. Catalog facts are copied only from a confirmed uploaded source before browser-driven receipt entry. Customer identities and tenant permissions remain enforced.

The worker, driver, manager and activity components are shared between demo and authenticated entry points. Demo differs in how its isolated identities are issued, not in transaction validation or receipt creation. The sidebar uses the original dark treatment, and phone workflows retain a physical device frame. The manager and ERP use the available desktop area.

## Challenge criteria

| Requirement | Current evidence | Acceptance still needed |
| --- | --- | --- |
| Native audio-to-audio | Gemini Live via Vertex AI, streamed PCM, interruptions and spoken tool calls | Real microphone/noisy-dock acceptance and measured response-time distribution |
| Indic and mixed speech | English, Hindi, Telugu, Tamil and Hinglish; per-session language policy | Accent and code-switch evaluation with representative speakers; no claim of dedicated Tanglish coverage |
| Action-oriented workflow | Gate entry, document extraction, receipt/claim/ledger transaction, browser ERP entry, POD | Passed local sandbox run with uploaded invoice/LR, approval, browser ERP entry and POD; record the submission demonstration |
| Multi-step decisions | Missing-field collection, document evidence, corrections and policy checks | Capture the complete sequence in the submission video |
| Human approval | Version-bound manager decisions and reporting assignments | Demonstrate one approval-required exception |
| Transaction safety | Explicit read-back, atomic local records, retries and local undo | Internal ERP reversal is compensated; third-party reversals require separate adapter support |
| Visibility | Live steps, protected screenshots, receipt status and opt-in response diagnostics | Show real measurements; no sub-second guarantee is asserted |
| Commercial viability | Concrete logistics receiving use case and countable completed transactions | Live counters and server response samples are now persisted and tenant-scoped. Paired labor/cost reporting is implemented; measured baseline effort, error rate, cost per completed transaction and ROI still require observed trials |
| Gemini Enterprise | Gemini/Vertex AI and ADK dependencies and agent code are present | Enterprise agent registration/publication is not demonstrated; the supplied challenge text does not explicitly require it |

## Deployment limits

The container builds the web app, includes Chromium and Poppler, and exposes only the gateway port. Customer cloud startup requires configured Firebase, native Firestore and private GCS media storage. Those cloud resources, credentials, indexes, domain/SMS settings and actual provider delivery need deployment-specific verification.

The private ERP now supports private Cloud Storage snapshots via `ERP_GCS_BUCKET`. Each request loads a generation-pinned database, and each mutation must upload successfully using a generation precondition before returning success. Stale writers fail instead of overwriting. Local files are an atomic cache, not the cloud source of truth. First-party Firestore records remain authoritative for Bolo workflows. Cloud startup rejects internal ERP without durable storage configuration. Real-bucket restore acceptance remains required. Multiple-instance reference ERP operation, full restart recovery, third-party compensation, backup/restore and load/security acceptance are not completed by these changes. Do not describe the prototype as a fully certified production SaaS or claim a public cloud deployment was performed.

Anonymous demo workspaces expire after two hours; creation and model requests are rate-limited. External messaging/configuration is blocked in the public demo. Retention cleanup for expired uploaded files and demo tenants remains operational work.

## Current release checks

The read-only cloud preflight on 4 December 2026 found the existing Bolo service missing six settings: Firebase web API key, auth domain, project ID, web app ID, private media bucket and ERP snapshot bucket. Secure-cookie, fixture-disable and internal-ERP flags were also not explicitly configured. The deployed service is an older revision; local changes have not been deployed. Gemini Enterprise app discovery returned HTTP 403, so app existence and publication cannot be verified. See `docs/competition-acceptance.md` for reproducible acceptance commands.
