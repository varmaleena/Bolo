# Bolo

**Voice-first operations for teams that work beyond a desk.**

Bolo turns delivery documents and spoken updates into a structured receiving workflow. Employees speak in their preferred language, Gemini extracts readable document details, and managers review exceptions before operational records are committed.

Built for warehouse, transport and receiving teams, with separate employee, manager and organization administration experiences.

## How it works

1. **Sign in and join your organization.** Employees use verified phone sign-in; organization owners use Google sign-in and invite their team.
2. **Upload the source document.** Add a challan, invoice, purchase order or goods photo. Gemini summarizes the document and extracts readable fields and line items.
3. **Describe what actually arrived.** Report received quantities, shortages and damage by voice. Bolo asks for missing information rather than inventing values.
4. **Review and confirm.** Bolo reads back the proposed delivery. Corrections update the draft; exceptions follow the configured approval policy.
5. **Create records and follow the outcome.** Confirmed workflows produce goods receipts, claim drafts, shortage records and review documents. External delivery and ERP posting depend on organization configuration.

The dock workflow also supports driver gate entry, seal checks, supervisor counts and driver proof-of-delivery acknowledgment.

## Product capabilities

| Area | Implementation |
| --- | --- |
| Multilingual voice | English, Hindi, Telugu, Tamil and Hinglish; live audio, interruption handling and reconnect support |
| Document understanding | JPEG, PNG, WebP and unlocked PDF intake, up to 12 MB and 20 PDF pages; extracted fields, line items and image summaries |
| Identity and organizations | Firebase identity verification, revocable server sessions, invitations, employee directory and reporting assignments |
| Receiving and approvals | Explicit confirmation, versioned corrections, policy checks and manager review |
| Documents and records | Goods receipts, inventory views, claim drafts, shortage ledger, manager review PDFs and customer billing workflows |
| External delivery | Configurable SMTP email, Google Sheets and WhatsApp adapters with delivery status tracking |
| Connected ERP | Browser-driven receipt entry, recorded skills, Gemini computer-use recovery and a read-only ERP view |
| Demo console | One screen with sidebar navigation for Driver, Supervisor, Manager and Company ERP (read-only, same origin) |

Normal runtime uses persisted records and actual model responses. Unknown or unreadable document fields remain unknown. Demo fixtures are explicitly separated from normal runtime. A prepared claim is not a sent claim: delivery status is tracked independently.

## Architecture

```mermaid
flowchart LR
    UI[React application] --> API[FastAPI gateway]
    UI <-->|WebSocket audio| LIVE[Gemini Live voice session]
    LIVE --> API
    API --> VISION[Gemini document analysis]
    API --> WORKFLOW[Validation, confirmation and approval]
    WORKFLOW --> STORE[(SQLite or Firestore)]
    WORKFLOW --> PDF[PDF documents and evidence]
    WORKFLOW --> OUTBOX[Notification outbox]
    OUTBOX --> CHANNELS[Configured delivery channels]
    WORKFLOW --> BROWSER[Playwright and Gemini computer use]
    BROWSER --> ERP[Connected web ERP]
```

| Layer | Technology |
| --- | --- |
| Web application | React 19, TypeScript, Vite |
| Application server | Python, FastAPI, Pydantic, Uvicorn |
| AI and orchestration | Google Gemini through Vertex AI, Google Gen AI SDK, Google ADK |
| Browser automation | Playwright with Gemini computer-use fallback |
| Authentication | Firebase Authentication and server-side Bolo sessions |
| Persistence | SQLite for local development; optional Firestore and Cloud Storage |
| Document processing | Pillow, pypdf, ReportLab and Poppler for PDF previews |

Model IDs, voices and regions are centralized in [config/models.yaml](config/models.yaml). Google Cloud application-default credentials authenticate model requests; model access and regional availability must be configured for your project.

## Local development

### Prerequisites

- Python 3.11 or later and Node.js 22.18 or later. The frontend tests use Node's built-in TypeScript support.
- A Google Cloud project with Vertex AI enabled, access to the configured models and application-default credentials.
- A Firebase project configured for Google and Phone authentication. Enable the required SMS regions and authorized domains.
- Chromium for browser automation. Install Poppler when using PDF evidence previews.

### Install dependencies

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m playwright install chromium
npm --prefix web ci
```

### Configure identity and Google Cloud

```powershell
gcloud auth application-default login
$env:GOOGLE_CLOUD_PROJECT = "your-google-cloud-project"
$env:BOLO_LIVE_MODELS = "1"
$env:BOLO_ALLOW_DEMO_DATA = "0"
$env:BOLO_INTERNAL_ERP = "1"
$env:BOLO_PUBLIC_DEMO = "1" # Optional isolated judge demo; customer login remains separate.
$env:BOLO_COOKIE_SECURE = "0" # Local HTTP only. Use secure cookies with HTTPS.
```

Configure the public Firebase web settings and authentication providers using the [identity setup guide](docs/identity-and-organizations.md). Keep service-account keys, session credentials and provider tokens outside version control. The application reads environment variables; it does not automatically load a `.env` file.

### Run on a single origin

```powershell
npm --prefix web run build
python -m uvicorn gateway.main:app --host 127.0.0.1 --port 8010
```

Open **[http://127.0.0.1:8010](http://127.0.0.1:8010)**. FastAPI serves the built frontend, HTTP APIs and WebSockets under the same origin.

For frontend hot reload, run the gateway on port `8000` and `npm --prefix web run dev` in a second terminal. Vite serves port `5173` and proxies API and WebSocket requests to `8000`.

### Create your organization

1. Open `/login`, select Organization and sign in with Google.
2. Create your organization and invite employees from `/organization`.
3. Assign each employee's access role, job role and reporting manager.
4. Employees accept their invitation using the invited account and choose their preferred language.

Invitations do not send themselves. Share the invitation link through your organization's approved channel. The opt-in public demo uses isolated, expiring server-issued roles without OTP. These roles cannot access customer organizations. See [judge access](docs/judge-access.md).

## Application routes

| Route | Purpose |
| --- | --- |
| `/` | Public homepage |
| `/login` | Employee and organization sign-in |
| `/worker` | Voice-first employee workflow |
| `/manager` | Approvals, review documents and operational oversight |
| `/organization` | Employee directory, invitations and administration |
| `/workspace` | Live execution steps and browser evidence |
| `/connected-erp` | Company ERP inside the application; `/erp` is a compatibility alias |
| `/demo` | Role-based demonstration console |
| `/health` | Server health |
| `/api/runtime` | Runtime capability and integration status |

Workspace access depends on the signed-in membership. The public demo uses independent server-issued roles in an isolated workspace; changing a sidebar label never grants access to customer data.

## Configuration and persistence

| Setting | Purpose |
| --- | --- |
| `GOOGLE_CLOUD_PROJECT` | Google Cloud project used by model clients |
| `BOLO_LIVE_MODELS` | Enables live model-backed paths |
| `BOLO_PUBLIC_DEMO` | Opt-in anonymous, isolated judge workspaces; keep disabled if not needed |
| `BOLO_INTERNAL_ERP` | Run the private tenant-isolated ERP behind the gateway |
| `BOLO_ALLOW_DEMO_DATA` | Explicit fixture mode; keep `0` for normal runtime |
| `BOLO_COOKIE_SECURE` | Secure-cookie flag; use `1` on HTTPS deployments |
| `BOLO_DATABASE_PATH` | Optional local database path |
| `USE_FIRESTORE` | Enables Firestore-backed persistence |
| `GCS_BUCKET` | Optional private cloud media storage |
| `BOLO_CONNECTED_ERP_URL` | Deployment-level connected ERP address; organization settings can override it |

Local records persist in `artifacts/bolo-live.sqlite3`, and uploads are stored under `artifacts/uploads`. Neither is committed. A fresh worker conversation clears its working delivery context; existing business records remain in the organization's history.

Email, Sheets, WhatsApp and external ERP access require their own credentials and configuration. Do not treat an installed adapter as an active integration. Local filesystem storage is not durable across Cloud Run instance replacement.

## Verification

```powershell
python -m pytest -q
npm --prefix web test
npm --prefix web run build
```

Browser workflow checks run against the development server on port `5173`:

```powershell
python scripts/check_worker_ui.py
python scripts/check_fresh_delivery.py
python scripts/check_demo_flow.py
```

Tests use isolated fixtures and temporary databases. They cover identity boundaries, workflow validation, approvals, document handling, ERP automation and UI behavior. Live cloud services, real account sign-in and provider delivery need separate acceptance testing with the deployment's configuration.

## Repository layout

```text
agents/          Agent orchestration, model configuration and document stores
apps/erp-demo/   Separate ERP reference application for integration demonstrations
config/          Models, job roles and workflow configuration
executor/        Playwright execution, skills and computer-use recovery
gateway/         API, identity, organizations and operational workflows
voice/           Live voice sessions, language policy and image analysis
web/             React application and frontend tests
tests/           Backend and integration tests
scripts/         Development, verification and demo utilities
infra/           Deployment configuration
docs/            Setup guides, workflow audits and demonstration material
```

## Deployment readiness

Bolo is an actively developed prototype with SaaS-oriented identity, organization and workflow boundaries. Production adoption requires deployment-specific validation of team permissions, exception handling, provider delivery, durable storage, backup and recovery, monitoring and load behavior. Enterprise SSO, full security review and operational service-level commitments are not established by this repository.

See the [identity and organization guide](docs/identity-and-organizations.md) and [receiving workflow](docs/receiving-workflow.md) for implementation details and known limitations.

See [single-origin architecture and challenge alignment](docs/single-origin-readiness.md) for the current stack, verified behavior and remaining deployment/competition evidence.

## Competition and production acceptance

The public demo uses fictional Ramesh (Driver), Suresh (Supervisor) and Priya (Manager), with empty isolated business records. Uploads and confirmed actions create its transactions. Manager → Deliveries → Automation details shows the agent's steps, ERP screenshots, measured demo counts and server voice samples; it does not invent ROI.

Cloud internal ERP requires `ERP_GCS_BUCKET`: private generation-checked snapshots must commit before a mutation is acknowledged. Cloud configuration generation defaults this to the private media bucket. Local development remains file-backed. Real-bucket restore, field acoustics, observed labor/cost trials and authenticated Gemini Enterprise companion publication remain release acceptance items.

Follow [competition acceptance](docs/competition-acceptance.md) for the current evidence, native-audio replay, paired impact report and read-only cloud preflight. Historical scripts are not proof of the current deployment.

The manager now continues from approval into one delivery case: versioned GRN/POD/discrepancy/claim documents, explicit stock disposition, verified ERP stock sync, driver dispute resolution and recovery closure. Technical execution details are optional within the delivery area; the separate Live workspace navigation item was removed. See [receiving workflow](docs/receiving-workflow.md).
