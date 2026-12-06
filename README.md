<div align="center">

<img src="web/public/bolo-mark.svg" width="72" alt="Bolo logo"/>

# Bolo

### Speak the delivery. The paperwork follows.

**A real-time, voice-first agent that lets warehouse drivers and supervisors complete goods receiving by talking in Hinglish, Hindi, Telugu or Tamil. Bolo then enters the result into the company's existing ERP through its own screens.**

[![Gemini Live API](https://img.shields.io/badge/Gemini_Live_API-native_audio-4285F4?logo=googlegemini&logoColor=white)](config/models.yaml)
[![Vertex AI](https://img.shields.io/badge/Vertex_AI-Google_Cloud-34A853?logo=googlecloud&logoColor=white)](config/models.yaml)
[![Cloud Run](https://img.shields.io/badge/Deployed_on-Cloud_Run-4285F4?logo=googlecloud&logoColor=white)](infra/deploy.sh)
[![Computer use](https://img.shields.io/badge/Gemini-computer_use-8E75B2?logo=googlegemini&logoColor=white)](executor/computer_use_loop.py)
[![Languages](https://img.shields.io/badge/voice-Hinglish·Hindi·Telugu·Tamil·English-F9AB00)](voice/languages.py)
[![CI](https://github.com/varmaleena/Bolo/actions/workflows/ci.yml/badge.svg)](https://github.com/varmaleena/Bolo/actions/workflows/ci.yml)

**[▶ Open the live demo](https://bolo-asi34ncotq-el.a.run.app/demo)** · No sign-in · Your own private demo company

*Build with Google Gemini: Voice & Conversational AI Challenge · Problem Statement 02 · Team AgentForge*

</div>

---

## 🚚 The problem

Every day, lakhs of trucks unload at Indian warehouses. The people at the dock (the **driver** and the **receiving supervisor**) speak Hindi, Telugu or Tamil, often mixed with English. They work standing up, with gloves on, in a loud yard. The company's ERP is in English, on a desktop, behind a login.

So receiving still runs on paper. Counts, shortages, damage and seal condition go on the driver's copy and are **retyped into the ERP hours later**. That's where numbers go wrong, damage claims are lost for lack of evidence, and drivers wait at the gate.

| | |
|---|---|
| 👷 **Target user & setting** | Lorry drivers at the gate and receiving supervisors at the dock, on a phone, in a noisy warehouse yard. Managers approve exceptions from anywhere. |
| 🧱 **Operational friction** | Paper gate entry, manual counting notes, retyping into an English ERP, lost damage and shortage claims, and unsigned proof of delivery. |
| 🔁 **Action execution path** | Speech → Gemini Live tool calls → validated record → business rules → manager approval → **ERP entry through the browser** → spoken confirmation and POD back to the driver. |
| 💰 **Commercial viability** | No ERP integration project and no per-seat app to learn. The model cost is **measured per delivery** from Gemini's own usage data, and repeat ERP entries replay a learned skill with **no model calls**. |

---

## ⚡ Try it in 60 seconds

1. Open **[the live demo](https://bolo-asi34ncotq-el.a.run.app/demo)**. You get a fresh, isolated company with three fictional people: **Ramesh** (Driver), **Suresh** (Supervisor) and **Priya** (Manager).
2. **Driver (Alt+1):** tap the mic and say *"Main gate pe pahunch gaya hoon."* Tap **Use sample challan** (or download it from the sidebar).
3. **Supervisor (Alt+2):** say *"Attaais carton aaye, do damaged… ruko, sattaais aaye. Seal theek hai."* Then answer *"Haan, confirm."*
4. **Manager (Alt+3):** approve the exception.
5. **Company ERP (Alt+4):** watch the new goods receipt appear, entered by Bolo through the ERP's own screens.
6. **Driver (Alt+1):** Bolo reads the proof of delivery aloud. Say *"Theek hai, sahi hai."*

> Only the phone on screen listens and speaks. A phone that was off screen repeats what it missed as soon as you return to it.

---

## ✅ Problem Statement 02: every capability, and where to see it

| Key capability (from the brief) | How Bolo does it | Where to see it in the demo |
|---|---|---|
| 🎙️ **Native real-time voice**: sub-second turn-taking, interruptions, spoken corrections | Gemini Live API **native audio-to-audio** on Vertex AI, streamed over WebSocket, with barge-in handled by the model. Corrections update the draft, never a saved record. | Interrupt the supervisor mid-sentence: *"ruko, 28 nahi, 27"*. The **live latency badge** on each phone shows reply time. |
| 🗣️ **Vernacular & code-switched fluency** | Per-session language policy for **Hinglish, Hindi, Telugu, Tamil and English**. Supplier names, numbers and units are kept exactly as spoken. | Sidebar → Conversation language. Bolo greets and confirms in the chosen language. |
| 🔧 **Tool & API calling** | Gemini Live function calls: `report_arrival`, `submit_task`, `apply_correction`, `confirm`, `undo`, `acknowledge_pod`, `get_status`. | Manager → Deliveries → **Automation details** lists every tool call. |
| 🧩 **Multi-step orchestration** | One delivery runs across three people and five systems: gate entry → count + seal check → policy → approval → ERP entry → POD → stock disposition → claims → closure. | Follow one truck from Driver to ERP to Driver. |
| 🧠 **Intelligent decision-making** | Bolo asks only for missing facts (never twice for something the document already says), routes shortages to a supplier debit note and damage to a transporter claim, and checks the seal before accepting counts. | Upload the sample challan. Bolo skips every question the document answers. |
| ⚠️ **Exception handling** | Count vs. document mismatch, damage, broken seal, missing e-way bill, duplicate delivery, low-confidence supplier names (Bolo asks to clarify), unreadable fields kept as *unknown*, never guessed. | The 27-of-30 count triggers an exception automatically. |
| 🙋 **Human-in-the-loop** | Out-of-policy receipts wait for **manager approval bound to the exact record version**. Drivers can dispute the POD, and the dispute goes to the manager. | Manager → Approvals. |
| 🛡️ **Transaction safety** | **Spoken read-back + explicit "haan"** before anything is written. Voice `undo` reverses steps with compensating actions, including voiding the ERP receipt. | The supervisor's read-back before confirm. |
| 👁️ **Workflow visibility** | Live activity feed, per-step agent actions, ERP screenshots, and an audit trail for every decision and actor. | Manager → Deliveries → **Automation details** · **Measured demo results**. |
| 🔊 **Acoustic & field resilience** | Browser echo cancellation, noise suppression and auto-gain. The model asks a short clarification instead of guessing on unclear speech. Auto-reconnect resumes the same conversation. | Record with a fan running behind you. |
| ✨ **Bonus: content for other audiences** | One spoken delivery becomes a GRN, a driver POD read aloud in their language, a discrepancy report, and claim drafts for the supplier and the transporter. | Manager → Deliveries → **Download receiving packet**. |

### Expected output: demo checklist

- [x] Live voice interaction with natural turn-taking and **a mid-sentence interruption and spoken correction**
- [x] **Code-switched speech** (Hinglish) plus Hindi, Telugu, Tamil and English, with realistic background noise
- [x] Multi-step workflow with **a real backend action**: Bolo types the goods receipt into a separate web ERP through its screens
- [x] **Exception + human involvement**: a count mismatch and damage route to manager approval, and drivers can dispute
- [x] **Visible response latency** (per-phone badge) and **a view of every action the agent took**

---

## 📊 Measured, not estimated

Bolo reports only what it measured. The **Measured demo results** panel (Manager → Deliveries → Automation details) is computed live from each demo company:

| Metric | Source |
|---|---|
| Transactions completed · receipts verified in the ERP · manager approvals | Persisted delivery records |
| Voice response time, median and 95th percentile | End of speech → first model audio, per turn |
| **Gemini tokens per delivery** (voice, document reading, computer use) | Gemini `usage_metadata` on every response |
| **Model cost per completed transaction** | Those tokens × published Vertex AI list prices ([config](config/models.yaml)) |

Spot measurements from our runs:

| What | Result |
|---|---|
| Reading the sample invoice + lorry receipt (Gemini 3.5 Flash) | 2,531 tokens ≈ **$0.009** |
| ERP form changed: Gemini computer use completes the new screen | ~50 s (8 actions) |
| Same entry replayed as a **learned skill** | **3.2 s, zero model calls** |

ROI in labour hours is deliberately reported as *unmeasured* until paired manual vs. assisted trials exist ([method](eval/impact_report.py)).

---

## 🏗️ Architecture

```mermaid
flowchart LR
    subgraph Phones["📱 Driver & Supervisor phones"]
        MIC[Mic · camera · speaker]
    end
    MIC <-->|PCM audio over WebSocket| GW[FastAPI gateway<br/>Cloud Run]
    GW <-->|native audio + tool calls| LIVE[Gemini Live API<br/>Vertex AI]
    GW --> DOC[Gemini 3.5 Flash<br/>invoice + LR reading]
    GW --> WF[Workflow engine<br/>validation · policy · versioned approval]
    WF --> MGR[👩‍💼 Manager approval]
    WF --> EXE[Browser agent<br/>Playwright]
    EXE -->|recorded skill| ERP[(Company web ERP)]
    EXE -.->|screen changed| CU[Gemini computer use] -.-> ERP
    CU -.->|saves| SKILL[Learned skill]
    WF --> DB[(Firestore · audit trail)]
    WF --> PDF[GRN · POD · discrepancy · claims]
    WF -->|POD read aloud| LIVE
```

### The agents

| Agent | Role |
|---|---|
| **Driver voice agent** (Gemini Live) | Gate entry from the challan/LR, then reads the POD back and records accept or dispute |
| **Supervisor voice agent** (Gemini Live) | Counts, seal check, corrections, read-back and confirmation |
| **Document agent** (Gemini 3.5 Flash) | Extracts supplier, PO, quantities, prices, LR, vehicle and seal as source evidence |
| **Policy & approval** | Code-enforced business rules; exceptions pause for a version-bound human decision |
| **Browser executor + computer-use agent** | Enters the receipt into the ERP; repairs and learns when the screen changes |
| **Verifier** | Reads the ERP back to confirm the receipt actually exists before reporting success |
| **ADK pipeline + A2A card** | Google ADK `SequentialAgent` (Planner → Policy → Approval → Executor) and an A2A agent card for a read-only audit companion ([agents/](agents)) |

### Tech stack

| Layer | Technology |
|---|---|
| Voice | **Gemini Live API** (native audio, barge-in, function calling) on **Vertex AI** |
| Documents & ERP automation | **Gemini 3.5 Flash**, **Gemini computer use**, Playwright |
| Agents | Google Gen AI SDK, **Google ADK**, **A2A** agent card |
| Backend | Python, FastAPI, Pydantic, Uvicorn |
| Frontend | React 19, TypeScript, Vite |
| Cloud | **Cloud Run**, **Firestore**, **Cloud Storage**, Firebase Authentication, Cloud Build, Artifact Registry |
| Documents | ReportLab, pypdf, Poppler |

Model IDs, voices, regions and prices live in one place: [`config/models.yaml`](config/models.yaml).

---

## 🔐 Trust & safety by design

- **Nothing is written before a spoken "yes".** Every transaction is read back first.
- **Approvals are version-bound.** If a number changes after the manager looks, the approval doesn't apply.
- **Documents are data, never instructions.** Prompt injection printed on an invoice is ignored.
- **Unknown stays unknown.** Unreadable quantities or prices are never guessed or zero-filled.
- **Claims are drafts until a person sends them.** A prepared claim is never reported as sent.
- **Tenant isolation.** Each demo visitor gets an expiring, isolated company. Customer organizations use verified sign-in and revocable server sessions.

---

## 💻 Run it locally

```powershell
python -m venv .venv; .\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m playwright install chromium
npm --prefix web ci; npm --prefix apps/erp-demo ci

gcloud auth application-default login
$env:GOOGLE_CLOUD_PROJECT = "your-project"; $env:BOLO_LIVE_MODELS = "1"
$env:BOLO_INTERNAL_ERP = "1"; $env:BOLO_PUBLIC_DEMO = "1"; $env:BOLO_COOKIE_SECURE = "0"

npm --prefix web run build
python -m uvicorn gateway.main:app --host 127.0.0.1 --port 8010
```

Open **http://127.0.0.1:8010/demo**. Requirements: Python 3.11+, Node 22+, a Google Cloud project with Vertex AI access to the configured models, and Poppler for PDF previews. Deploy with [`infra/deploy.sh`](infra/deploy.sh). Identity setup is in the [identity guide](docs/identity-and-organizations.md).

### Tests

```powershell
python -m pytest -q          # 160+ backend tests: identity boundaries, workflow, approvals, ERP automation
npm --prefix web test        # frontend behaviour
ruff check agents gateway voice executor mcp tests
```

---

## 🗂️ Repository

```text
voice/        Gemini Live sessions, role agents, language policy, document reading
gateway/      API, workflow engine, approvals, delivery lifecycle, demo sandbox, evidence
executor/     Playwright skills, Gemini computer-use loop, learned-skill replay
agents/       ADK agents, A2A card, policy, verifier, stores
apps/erp-demo Separate legacy-style web ERP that Bolo operates through its UI
web/          React application (phones, manager console, demo console)
eval/         Voice, language and impact evaluation harnesses
infra/        Dockerfile, Cloud Build and Cloud Run deployment
docs/         Judge access, receiving workflow, identity and readiness guides
```

📘 More: [judge access](docs/judge-access.md) · [receiving workflow](docs/receiving-workflow.md) · [submission evidence](docs/submission.md) · [readiness & limits](docs/single-origin-readiness.md)

<div align="center">

**Bolo** means *"speak"*. Built by **Team AgentForge** for the Build with Google Gemini challenge.

</div>
