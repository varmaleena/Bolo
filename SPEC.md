Bolo — End-to-End Build Spec for Antigravity
Nov 26, 2026 · @Leena Varma
Bolo turns one spoken Hinglish instruction into a completed, approved and audited task across ERP, Gmail and Sheets; this spec gives Antigravity everything needed to build it and win PS 02.
1. Winning thesis and judging map
One-line story: a warehouse supervisor says "Sharma Traders ka maal aaya hai, 25 carton, 3 damaged… ruko, 25 nahi, 28 carton" and 48 seconds later the ERP receipt, the supplier claim email and the shortage row exist, a manager approved the one exception, and Bolo says "Ho gaya." No API integration, no typing, no training.
The judges' feedback is your punch list. They said: prove end-to-end latency of voice plus browser automation on a noisy floor, and show how the verifier handles UI changes and low-confidence speech. Everything below is designed to answer those two asks on camera.
Core design decision (read this first): computer-use agents take several seconds per step, so a full ERP→Gmail→Sheets run cannot be "sub-second." We separate two clocks and show both on screen: voice latency (end of speech to first audio, target under 1 s) and task time (target about 60 s). Bolo talks immediately and narrates progress while the executor works. Do not claim the whole task is sub-second.
Judging criterion (weight)
What the prototype must visibly show
Use case and business impact (20%)
Real warehouse receiving pain; ROI card: ₹20–25 manual vs target AI cost per task, measured from real runs; per-task pricing
Gemini Enterprise capability (25%)
Manager approval card in Gemini Enterprise; "audit by asking" query answered from the audit log; Policy agent grounded on SOP docs in Drive; Bolo agent published and invokable via A2A
Product quality and execution (25%)
Zero-crash live demo; latency overlay; verifier recovering from a changed UI; undo; 25-task test set with success rate
Innovation and presentation (20%)
Zero-integration pitch (works on any web app), live spoken correction changing a field on screen, clear 3-minute story
User generated content (10%)
Bonus: spoken contribution turned into a Hindi voice note, English manager summary and WhatsApp-style text (section 12)
PS 02 checklist mapping
Requirement
Where it is met
Native audio, sub-second turn-taking, interruptions
Gemini Live API native audio; voice latency badge (section 4)
Hindi, Tamil, Hinglish, Tanglish
System prompt plus 5 scripted test utterances (section 12)
Tool and API calling
Live tools submit_task, apply_correction, confirm, undo, get_status
Multi-step orchestration
Planner→Policy→Executor→Verifier across 3 apps
Exception handling
Claim over ₹10,000, duplicate delivery, low-confidence speech
Human-in-the-loop
Manager approval in Gemini Enterprise
Transaction safety
Spoken read-back before commit; undo
Workflow visibility
Live workspace plus agent panel with step timings
Noise resilience
Noise-injected demo audio, confidence gate (section 4)
2. Architecture
Speech enters through the gateway and Gemini Live; only the ADK agents touch the apps, and Gemini Enterprise holds the human approval. The Executor is highlighted because it is the part no phone voice bot or ERP copilot has.
2A. Approved user story: Ramesh's 6 pm truck
Who: Ramesh, warehouse supervisor in Hyderabad, speaks Hinglish, wears gloves, works on a loud dock with an English-only ERP. Manager: Priya, operations manager, approves from her phone while travelling.
1.  Capture. Ramesh counts cartons, opens the Bolo PWA, and points the camera at the supplier challan. Bolo reads supplier, PO and invoice quantity and shows them on screen.
2.  Speak and correct. "Sharma Traders ka maal aaya hai, 25 carton, 3 damaged hain…" Bolo starts replying; Ramesh cuts in: "ruko, 25 nahi, 28 carton." Bolo stops mid-sentence; the quantity field flashes 25 → 28.
3.  Clarify. Supplier name heard with low confidence: "Sharma Traders ya Sharma Textiles?" Ramesh: "Traders."
4.  Read-back. Photo of damage taken. "28 carton aaye, 3 damaged, claim 12,400 rupaye. Confirm?" Ramesh: "haan." Nothing is written to any system before this point.
5.  Execute. Cloud browser creates the goods receipt, attaches the photo, drafts the claim email; the agent panel shows each step with timing.
6.  Approve. Claim above ₹10,000 pauses the task. Priya gets a push and a WhatsApp-style message with an approval card (supplier, 3 damaged, photo, ₹12,400, SOP clause). She taps Approve.
7.  Close. Claim email sent, Sheets shortage row added, Bolo tells Ramesh in Hindi: "Ho gaya. Receipt GR-1042, claim bheja gaya, Priya ne approve kiya."
8.  Next morning. Priya gets a digest (tasks, exceptions, claims, supplier damage scorecard) and asks Gemini Enterprise: "Show every claim Bolo filed this week above ₹10,000."
9.  UI change (live demo only). The ERP renames "Cartons received" to "Qty received"; the scripted step fails, the verifier flags it, computer use finishes the task, and the new step is saved.
Scope added by this story (specified in section 14): challan photo reading, a notification service with reminders and escalation, a spoken and pushed result back to the worker, the morning digest, and a supplier damage scorecard tile.
3. Stack, repo layout and setup
Model IDs change often. Antigravity must verify every ID below against the current Gemini API and Vertex AI model list on the day of the build, and put them in config/models.yaml only, never hard-coded.
Layer
Choice
Notes
Voice
Gemini Live API, native-audio model
Use Vertex AI Live (google-genai SDK, vertexai=True) for the Google Cloud story
Browser control
Gemini computer-use model + Playwright
Computer-use model takes screenshots and returns UI actions; Playwright executes them
Planning and verification
Gemini 2.5 Pro (planner), Gemini 2.5 Flash (policy, verifier, summaries)
Config-driven
Agents
Google ADK (Python)
Multi-agent: SequentialAgent, LlmAgent, custom BaseAgent for the executor
Agent hosting
Vertex AI Agent Engine
Deploy the ADK root agent; publish to Gemini Enterprise (A2A)
Gateway and apps
Cloud Run (FastAPI + WebSocket)
Min-instances 1 on demo day to avoid cold starts
Browser sandbox
Cloud Run service with Playwright + Chromium
Separate service, no inbound except from the gateway
State and audit
Firestore
Sessions, tasks, steps, approvals, audit
Files
Cloud Storage
Damage photos, screenshots, recordings
Observability
Cloud Logging, Cloud Trace
One trace per task, one span per step
Secrets
Secret Manager
Per-tenant app credentials, least privilege service accounts
Frontend
React + TypeScript + Vite + Tailwind
PWA, mobile-first worker view
Google Workspace
Gmail API and Sheets API
Used by the executor's fast path and for verification reads
Repo layout (monorepo)
bolo/
  config/            models.yaml, policies.yaml, tenants.yaml
  gateway/           FastAPI: /ws/voice, /api/tasks, /api/approvals, /api/audit
  voice/             Live session manager, tool declarations, VAD/noise settings
  agents/            ADK: root_agent.py, planner.py, policy.py, executor.py, verifier.py
  executor/          playwright_driver.py, computer_use_loop.py, skills/ (fast paths)
  apps/erp-demo/     Demo ERP web app (React or server-rendered), seeded data
  web/               worker PWA, live workspace, manager console, audit/ROI dashboard
  eval/              test_set.jsonl, audio/ (clean + noisy), run_eval.py, report.md
  infra/             terraform or gcloud scripts, cloudbuild.yaml, Dockerfiles
  docs/              architecture.md, demo-script.md, pitch.md
Environment setup (Antigravity, step 0)
1.  Create GCP project, enable: Vertex AI, Cloud Run, Firestore (Native), Secret Manager, Cloud Storage, Gmail API, Sheets API, Cloud Logging and Trace, Artifact Registry, Cloud Build.
2.  Service accounts: bolo-gateway, bolo-executor, bolo-agent; grant only the roles each needs.
3.  Python 3.11, google-adk, google-genai, playwright, fastapi, uvicorn, pydantic; Node 20 for web.
4.  Test Workspace account for Gmail and Sheets (OAuth, offline refresh token in Secret Manager).
5.  Run adk web locally to test agents before wiring voice.
4. Voice layer (Gemini Live)
The Live session is the worker's only interface. It listens, speaks, and calls tools; it never touches the browser itself. All business work goes through tools into the ADK agents.
Session config
• Response modality: AUDIO; input and output transcription on (drives the chat bubbles and the audit log).
• Automatic activity detection on, with barge-in enabled so the worker can interrupt Bolo mid-sentence.
• Voice: pick one Hindi-capable prebuilt voice; keep language_code unset or hi-IN and let the model follow the speaker into Tamil or English.
• Audio in: 16 kHz PCM mono from the browser AudioWorklet; audio out: 24 kHz PCM played via a jitter buffer. Stream over WebSocket through the Cloud Run gateway.
• Session resumption and context compression on, so a long task survives a dropped connection (reconnect with the resumption handle).
Live tool declarations (the voice agent's entire API)
Tool
Arguments
Behaviour
submit_task
utterance_summary, entities (supplier, quantity, damaged, unit, po_ref?), language, confidence
Creates a task, starts Planner; returns task_id and a plan preview
apply_correction
task_id, field, new_value, heard_as
Patches the task; Planner re-plans; executor edits the live field
read_back
task_id
Returns the exact sentence Bolo must speak before commit
confirm
task_id, decision (yes/no)
Commits or cancels after read-back
undo
task_id
Reverses completed steps (compensating actions)
get_status
task_id
Returns step list; Bolo narrates progress
Make the long-running tool calls non-blocking (behavior: NON_BLOCKING where supported) so Bolo keeps talking while the executor works, and use SILENT results for status events that need no speech.
System prompt requirements (voice agent)
1.  Persona: calm warehouse back-office assistant; short sentences; max two sentences per turn while a task runs.
2.  Reply in the language the worker used last; code-switch naturally (Hinglish, Tanglish). Keep supplier names, units and numbers exactly as spoken.
3.  Never invent a field. If supplier, quantity or damaged count is missing or ambiguous, ask one question.
4.  A correction ("ruko", "nahi", "actually", "illa", "maatru") during a running task must call apply_correction, never restart the task.
5.  Always read_back and wait for an explicit yes ("haan", "theek hai", "confirm") before confirm. Silence is not consent.
6.  Numbers are read back digit-clear ("twenty-eight" in the worker's language), and money with the ₹ amount.
Noise and low-confidence handling (answers the judges' second ask)
• The model returns confidence per entity in submit_task. If any entity is below 0.8, or the transcript differs from the entity (for example a supplier name not in the master list), Bolo must ask a targeted clarification: "Sharma Traders ya Sharma Textiles?"
• Supplier names are fuzzy-matched against the supplier master in Firestore (rapidfuzz); a match under 0.85 forces clarification, never a guess.
• Quantities above a plausibility threshold (for example more than 3x the PO quantity) trigger a spoken confirm even if confidence is high.
• Demo audio: mix factory noise at roughly 10 dB SNR into the test clips and into the live demo through a speaker; record the confidence overlay on screen.
• Browser capture: getUserMedia with echoCancellation, noiseSuppression and autoGainControl on.
Latency measurement (shown on screen)
• Voice latency = time from the end of the worker's speech (server VAD end) to the first output audio byte at the browser. Log per turn; show last value and rolling p50 and p95 in the agent panel.
• Task time = submit_task to final "Ho gaya" audio. Show a running timer.
• Per-step durations come from Cloud Trace spans and are shown beside each step in the agent panel.
5. ADK agents
The Live voice session is not an ADK agent; it calls the ADK root agent (bolo_orchestrator) over an internal function. The root agent is deployed to Vertex AI Agent Engine and is also what Gemini Enterprise invokes via A2A.
Agent
ADK type
Model
Input → output
Key rule
Planner
LlmAgent
Gemini 2.5 Pro
Task entities → ordered Plan (JSON schema)
Re-plans on correction; never executes
Policy
LlmAgent + tools
Gemini 2.5 Flash
Plan → PolicyDecision (ok / needs_approval / block, reasons)
Reads policies.yaml and SOP docs from Drive; rules in code are authoritative, LLM explains
Approval
custom BaseAgent
none
Pending approval → waits
Pauses the workflow (long-running tool), resumes on manager decision
Executor
custom BaseAgent
computer-use model
Plan step → StepResult + screenshot
Fast path first, computer use fallback (section 6)
Verifier
LlmAgent (vision)
Gemini 2.5 Flash
Screenshot + expected state → pass / retry / undo
Runs after every step
Workflow shape: SequentialAgent[Planner → Policy → ApprovalGate → ExecutorLoop(Executor → Verifier)]. ExecutorLoop is a LoopAgent over plan steps with max_retries=2 per step.
Pydantic contracts (implement exactly)
class TaskEntities(BaseModel):
    supplier: str; supplier_id: str | None
    cartons_received: int; cartons_damaged: int
    po_ref: str | None
    language: str; confidence: dict[str, float]

class Step(BaseModel):
    id: str; app: Literal['erp','gmail','sheets']
    action: str                       # e.g. create_goods_receipt
    params: dict; expected_state: str # natural-language assertion for verifier
    compensation: str | None          # how to undo

class Plan(BaseModel):
    task_id: str; steps: list[Step]; version: int   # version++ on each correction

class PolicyDecision(BaseModel):
    verdict: Literal['ok','needs_approval','block']
    reasons: list[str]; claim_value_inr: float | None
Plan for the hero task (receiving with damage)
1.  erp.create_goods_receipt (supplier, cartons received, damaged, PO).
2.  erp.attach_photo (damage_photo).
3.  gmail.draft_claim (to supplier, claim value, photo).
4.  Policy gate: claim value above ₹10,000 → needs_approval.
5.  gmail.send_claim (only after approval).
6.  sheets.append_shortage_row.
7.  voice.confirm (spoken "Ho gaya" with summary).
Policies in config/policies.yaml (code-enforced)
Rule
Condition
Outcome
Claim limit
claim value > ₹10,000
needs_approval (manager)
Duplicate
same supplier + PO + quantity within 24 h
needs_approval, reason "possible duplicate"
Missing data
supplier, quantity or damaged count absent
ask worker, no plan
Over-receipt
received > PO quantity × 1.1
block with reason
Low confidence
any entity confidence < 0.8
clarify before plan
Corrections: apply_correction increments Plan.version, Planner emits a diff, and the Executor edits only affected fields. If the ERP form is already submitted, the plan gains an "amend receipt" step instead of creating a second receipt. The claim value recalculates automatically (damaged × unit price × claim rate), which is why "28 carton" changes the ₹ amount the worker hears in the read-back.
5A. Enterprise agent design (supersedes the agent table in section 5 where different)
Principle: the model decides what to do; code and permissions decide what is allowed. Voice is only the front door. State lives outside the agents. Every tool call is authorised, redacted, traced and costed.
This drawing supersedes the diagram in section 2 for implementation. The Live agent never touches the apps; the manager reaches the orchestrator through A2A; every call passes the controls band.
Orchestration pattern: bolo_orchestrator is the root ADK agent. It is a SequentialAgent over the stages below. ExecutorLoop is a LoopAgent; Gmail draft and Sheets log may run in a ParallelAgent. The same root agent is reachable from the Live voice session (internal call) and from Gemini Enterprise (A2A). Task state is kept in ADK session state under fixed keys (task_id, entities, plan, policy, approval, step_results) and mirrored to Firestore on every change.
Agent roster, tools and permissions
Agent
Type / model
Tools it may call
Access
Build priority
Intake
LlmAgent, Flash (vision)
read_challan, lookup_supplier, lookup_po
read
Stretch: fold into Policy for MVP
Planner
LlmAgent, Pro
get_task_state, get_skill_catalog
read
MVP
Policy
LlmAgent, Flash + code rules
check_limits, check_duplicate, search_sop
read
MVP
Exception handler
LlmAgent, Flash
ask_worker, escalate_to_manager
write (notify only)
Stretch: fold into Policy for MVP
Approval
custom BaseAgent
request_approval, send_notification, schedule_reminder
write (notify only)
MVP
Executor
custom BaseAgent, computer-use model
run_skill, computer_use_step, save_skill
write (browser only, allowlisted domains)
MVP
Verifier
LlmAgent, Flash (vision)
capture_screen, read_erp_receipt, read_sheet_row, read_sent_mail
read only
MVP
Closer
LlmAgent, Flash
write_audit, update_supplier_stats, notify_worker
write (audit, stats)
Stretch: fold into Approval for MVP
Insights (Gemini Enterprise only)
LlmAgent, Flash
query_audit, supplier_scorecard
read only, parameterised
MVP for the audit-by-asking demo
MCP servers (build as one Cloud Run service with several mounted servers, or three small ones)
Server
Tools
Backed by
Used by
Access
bolo-data-mcp
lookup_supplier, lookup_po, check_duplicate, get_task_state
Firestore
Intake, Policy, Planner
read
bolo-audit-mcp
write_audit, query_audit, supplier_scorecard, update_supplier_stats
Firestore
Closer, Insights
query_* read only; write_* Closer only
bolo-comms-mcp
request_approval, send_notification, schedule_reminder, read_sent_mail, read_sheet_row
FCM, Cloud Tasks, Gmail API, Sheets API
Approval, Verifier, Closer
per-tool
Local tools (not MCP)
run_skill, computer_use_step, capture_screen, save_skill
Playwright + Chromium in the executor service
Executor, Verifier
needs a live session and low latency
• Every MCP tool takes tenant_id and task_id, validates them against the caller's identity, and rejects free-form queries: audit queries are parameterised templates, never model-written SQL.
• Give each agent only its own tools through ADK's MCP toolset with a tool_filter. The Verifier gets read tools only; the Insights agent gets read-only tools only.
• Verify before building: check the current ADK documentation for the MCP toolset class, tool_filter option, A2A exposure helper and Agent Engine deployment syntax. These APIs change, so record what you used in docs/assumptions.md.
Cross-cutting controls (build as ADK callbacks and plugins, not scattered code)
Control
How
Demo evidence
Authorisation
before_tool_callback checks role, tenant and an allowlist of tools per agent; denies and audits otherwise
Show one denied call in the audit log
PII redaction
before_model_callback and the gateway redact phone numbers and bank details from transcripts and logs (Sensitive Data Protection or a regex layer for the demo)
Redacted transcript in the audit view
Observability
OpenTelemetry to Cloud Trace: one trace per task, one span per agent and tool call; structured logs carry task_id
Per-step timings in the agent panel link to traces
Cost meter
Token usage metadata and audio minutes recorded per call into tasks/{id}.cost; computer-use calls counted separately
Cost per task tile on S5 comes from real data
Evaluation
ADK eval sets for text-level task cases (adk eval), plus run_eval.py replaying noisy audio clips and challan images; results stored per commit
S6 report; run before every demo
Session store
Firestore with session resumption handle and ADK session state mirror
Kill the connection mid-task and resume
Failure behaviour (state this in the pitch): a denied tool, a failed verification or a model error never results in a silent write. The task pauses, the audit log records why, and the worker and manager are told.
MVP cut if time is short: keep Planner, Policy, Approval, Executor, Verifier and Insights. Fold Intake and Exception handling into Policy, and Closer into Approval. Keep all cross-cutting controls, but implement PII redaction with a simple pattern-based filter first.
Repo additions: mcp/data_server.py, mcp/audit_server.py, mcp/comms_server.py, agents/callbacks.py (authz, redaction, cost), agents/plugins/tracing.py, eval/adk_evalsets/.
6. Executor and Verifier (the reliability core)
Principle: computer use is the product story, determinism is the demo insurance. Build the executor as a hybrid so a live demo cannot fail on a model hiccup, while the pitch stays "works on any app, even with no API."
Executor loop (per plan step)
1.  Skill fast path: if executor/skills/<app>_<action>.py exists (a recorded Playwright script using stable selectors), run it. Used for the hero flow so timing is predictable.
2.  Computer-use path: if no skill exists, or the skill fails, run the Gemini computer-use loop: screenshot → model returns an action (click, type, scroll, key) → Playwright executes → new screenshot, until the step's expected_state holds or 12 actions are used.
3.  Learning: when computer use succeeds on a step that had no skill, save the action trace as a candidate skill (shown in the UI as "Bolo learned this step"). This is a strong innovation talking point and needs no extra training.
4.  Safety: per-tenant domain allowlist; the browser only visits the ERP, Gmail and Sheets origins; per-action confirmation required for anything the Policy agent marked sensitive; a per-step action cap; no credential typing by the model (credentials injected by Playwright from Secret Manager).
Verifier
• After every step, capture a screenshot plus the DOM text of the relevant region. The verifier compares them with expected_state (for example "Goods receipt GR-1042 shows Supplier Sharma Traders, Received 28, Damaged 3").
• Output: pass, retry (with a hint such as "field label moved"), or undo (state is wrong and unsafe to continue).
• Cross-check with a second source where possible: after the Sheets step, read the row back through the Sheets API; after sending the claim, read the Gmail Sent folder via API. Two independent signals avoid trusting one screenshot.
UI-change resilience (answers the judges' first ask, shown live)
• Ship the demo ERP with a ?ui=v2 toggle that renames "Cartons received" to "Qty received", moves the field, and changes a button's colour.
• Run the hero task once on v1 (fast path), then flip to v2 on camera: the skill fails its selector check, the verifier flags "expected field not found", the executor falls back to computer use, completes the task, and the UI shows a toast "UI changed. Bolo adapted. New skill saved (v2)."
• Count this as a headline metric: "adapted to UI change without human help: yes".
Undo and compensation
• Every step has a compensation (void goods receipt, delete Gmail draft, mark Sheets row cancelled). A sent email cannot be unsent: therefore the claim email is only sent after read-back confirm and approval, and the undo window applies to ERP and Sheets steps plus a follow-up "claim withdrawn" email.
• Idempotency keys on every write (task_id + step_id) so retries never create duplicate receipts.
Concurrency and speed
• Run the Gmail draft and the Sheets append in parallel browser contexts only if the two steps are independent; the hero flow keeps them sequential except the approval wait, which runs in parallel with the Sheets step.
• Keep one warm authenticated browser context per tenant; never log in during a task.
• Budget for the hero flow (record it in the eval): ERP step ≤ 15 s, Gmail draft ≤ 12 s, approval wait excluded from the task timer but shown separately, Sheets ≤ 8 s.
7. Target apps
The computer-use agent must operate real web UIs, so build them as ordinary human-facing apps, not as APIs with a skin.
Demo ERP (apps/erp-demo, deployed on Cloud Run)
• Looks like a plain legacy ERP: left nav (Purchasing, Inventory, Goods Receipt, Suppliers), dense forms, English-only labels. This contrast is the pitch.
• Login page (credentials injected by the executor, never spoken).
• Goods Receipt form: Supplier (autocomplete), PO reference, Cartons received, Damaged, Unit price (auto from PO), Attachment, Remarks, Submit. Validation errors shown inline. After submit: receipt number GR-#### and a detail page with status.
• Seed data: 12 suppliers (including near-duplicates like "Sharma Traders" and "Sharma Textiles"), 10 open POs, one prior receipt for the duplicate-detection demo.
• Also: amend receipt, void receipt (for undo), and the ?ui=v2 layout toggle (section 6).
• Store in Firestore or Cloud SQL (SQLite is fine for the demo); expose no public API to the agent, only the UI. An internal read endpoint for the verifier cross-check is allowed.
Gmail (real Workspace test account)
• Executor uses the Gmail web UI in the browser for the demo shot (compose, attach photo, send). The Gmail API is used only for verification reads (Sent folder) and for drafts in the fast path.
• Claim email template (Hinglish-aware, English body by default, language configurable): supplier name, PO, damaged count, claim value in ₹, photo attached, reply-by date.
Google Sheets (real Workspace test account)
• Sheet "Shortages & Claims" with columns: Date, Task ID, Supplier, PO, Received, Damaged, Claim ₹, Approval status, Approver, Email thread link.
• Executor appends via the Sheets UI; verifier reads the row via the Sheets API.
Damage photo: the worker taps the camera in the PWA before or during the call; the file is stored in Cloud Storage and handed to the executor as an attachment path. For the demo, preload damage_photo.jpg.
8. Gemini Enterprise, approvals and data model
Gemini Enterprise is worth 25% of the score, so it must be visibly central, not a side mention. Verify current Gemini Enterprise agent-registration and A2A steps in Google's docs and your hackathon workshop material before building; product surfaces change. Build to the contract below, and keep a built-in fallback so the demo never depends on one console.
Four Gemini Enterprise touchpoints (all four must appear in the demo)
1.  Published agent: deploy the ADK root agent to Vertex AI Agent Engine, expose its A2A agent card, and register it in Gemini Enterprise so a manager can invoke "Bolo" there.
2.  Approval card: when Policy returns needs_approval, the agent (long-running tool) sends a structured request to the manager inside Gemini Enterprise: task summary, supplier, damaged count, claim ₹, photo thumbnail, policy reason, and Approve / Reject / Ask worker buttons. The decision returns to the paused workflow.
3.  Audit by asking: the manager types or says "Show every claim Bolo filed today above ₹10,000"; the agent answers from Firestore audit data through a read-only query tool (parameterised queries only; never free SQL from the model).
4.  Grounded policy: SOPs and limits (claim thresholds, approved suppliers, damage-claim procedure) live as docs in a Drive folder connected as a data store; the Policy agent cites the SOP clause in its reason ("SOP-7: claims above ₹10,000 need manager approval").
Fallback (build in parallel, never skip): a /manager page in our web app showing the same approval card, backed by the same approval API. If Gemini Enterprise is slow during the live demo, the manager approves on the fallback page and the story is unchanged. Record the Gemini Enterprise path as a backup video.
Approval protocol
• approvals/{id}: task_id, requested_at, payload, status (pending, approved, rejected, expired), approver, decided_at, reason.
• The workflow suspends at ApprovalGate and resumes via a callback (POST /api/approvals/{id}/decision, signed). Timeout after 30 minutes → Bolo tells the worker "manager approval pending" and the task stays resumable.
• On reject, the Executor runs compensations for steps already done where policy requires, and Bolo tells the worker why.
Firestore data model
Collection
Key fields
tenants/{t}
name, allowed_domains, policies_ref, languages
sessions/{s}
tenant, worker_id, language, live_session_handle, started_at
tasks/{task}
tenant, session, entities, plan_version, status, claim_inr, timings{voice_ms, task_ms}, metrics
tasks/{task}/steps/{n}
action, app, status, started_at, duration_ms, screenshot_uri, verifier_verdict, path (skill or computer_use), retries
approvals/{id}
as above
audit/{event}
tenant, task, actor (worker, agent, manager), event, before, after, ts, trace_id
skills/{id}
app, action, ui_version, selector_script, learned_from_task
Every state change writes an audit event, including each spoken correction (heard_as, old value, new value) and each approval decision. This is the "every step is visible and audited" claim.
9. Screens
The judges see a 1–2 minute video and a live demo, so the screens must make the invisible visible: language, latency, every action, every human touchpoint. Design for a 1920×1080 screen recording with the phone view docked on the left. Use the deck's palette (blue #1A73E8, red #C5221F, green #188038, orange #E37400 on light grey-blue cards) and large type; no screen should need explaining.
#
Screen
Who
Must show
S1
Worker phone (PWA)
Supervisor
Big mic button with listening / thinking / speaking states; chat bubbles with live transcript; language chip (Hindi, Tamil, Hinglish detected); confidence warning chip when audio is unclear; camera button for the damage photo; Undo button; read-back card with the fields and ₹ amount in large type
S2
Live workspace
Judges
Tabs ERP · Gmail · Sheets streamed from the sandbox browser (screenshot stream at 2–4 fps, or CDP screencast); a visible cursor overlay showing where Gemini clicks; a highlight flash on the field that changed after a correction (25 → 28); badge "Fast path" or "Computer use" per step
S3
Agent panel
Judges
Step list with status icons (done, running, waiting approval, pending); per-step duration; policy decision with SOP citation; Voice latency badge (last, p50, p95); Task time running clock; correction timeline ("heard: ruko, 28 → field Cartons 25→28"); human-intervention marker on the approval step
S4
Manager approval
Manager
Approval card in Gemini Enterprise (and the /manager fallback): summary, photo, ₹ claim, reason, Approve / Reject; "Ask Bolo" box for audit queries
S5
Audit and ROI
Business buyer
Table of tasks with filters; trace link per task; KPI tiles: tasks completed, automation rate (no human other than the approver), median task time, corrections handled, exceptions caught, errors avoided, language mix, cost per task vs manual; ROI calculator slider (tasks/day, operators)
S6
Eval report
Judges
Test-set results: success rate, p50/p95 voice latency, p50/p95 task time, noisy vs clean accuracy, UI-change recovery, by language
Layout of the demo screen (S1 + S2 + S3 together): phone on the left (about 25%), workspace in the centre (about 50%), agent panel on the right (about 25%), a thin top bar with the tenant name, language chip, the two clocks, and a red "Human approval required" banner that appears only during the approval wait.
Micro-interactions that win the room
• When the worker says "ruko", Bolo's audio stops within a beat and the S1 bubble shows "Interrupted".
• The corrected field in S2 flashes yellow and the S3 timeline adds the correction line.
• Read-back card appears in S1 while Bolo speaks the same sentence.
• The approval banner turns green when the manager approves, and the executor resumes visibly.
• A final "Ho gaya" screen with a receipt summary: GR number, email thread link, sheet row link, time saved.
Build notes for the UI: use WebSocket events transcript, plan, step_update, screenshot, approval, latency, audit; one event schema shared by S1, S2, S3 so the demo cannot show state the backend does not have.
10. Enterprise SaaS hardening
The prototype is judged on the demo, but a short, honest "enterprise-ready" slide and a few real controls raise the Execution and Commercial scores. Build the controls below; describe the rest as roadmap, labelled as such.
Area
Build now
Roadmap (say so)
Tenancy
tenant_id on every document and every query; per-tenant config, policies, app credentials
Per-tenant projects, regional data residency (India)
Auth
Firebase Auth or Identity Platform; roles: worker, manager, admin; signed WebSocket tokens
SSO (SAML/OIDC), SCIM
Credentials
Secret Manager; injected by Playwright, never visible to the model or the transcript
Vault-style rotation, per-worker delegated access
Agent safety
Domain allowlist, action cap per step, sensitive-action confirmation, read-back before commit, idempotency keys
Red-team suite, prompt-injection filters on screen text
Prompt injection
Treat all on-screen and email text as data; the executor never follows instructions found in pages
Screen-content classifier
Observability
Cloud Trace span per step, structured logs with task_id, error budget dashboard
SLO alerting, per-tenant cost metering
Privacy
Voice audio not stored by default; transcripts redacted for phone numbers; retention setting per tenant
DPDP Act consent and deletion workflows
Reliability
Retries, compensation, resumable approvals, Live session resumption
Multi-region executor pools
Deployment
• Three Cloud Run services: gateway (WebSocket, API), executor (Playwright, Chromium, 2 vCPU, 4 GiB, concurrency 1), erp-demo. The web app on Firebase Hosting or Cloud Run.
• ADK root agent on Vertex AI Agent Engine; the gateway calls it by resource name.
• Cloud Build pipeline: lint, unit tests, container build, deploy. A make demo-up and make demo-reset (reseed ERP, clear Sheets rows, reset Firestore) so the demo can be rerun in under a minute.
• Warm path: gateway min-instances 1, executor min-instances 1, pre-authenticated browser contexts, model clients created at startup.
11. Build plan for Antigravity
Feed Antigravity this document as the spec, then run the phases in order. Section 14 adds scope from the approved user story and supersedes sections 9 and 11 wherever they differ. Section 15 then cuts the demo down to three screens and overrides sections 9, 14.3 and 14.5 wherever they differ. Each phase ends with an acceptance test; do not start the next phase until it passes. Check the hackathon's prototype deadline on the Hack2skill dashboard and work backwards; the order below is by risk, hardest first.
Master prompt (paste first)
You are building "Bolo", a voice-driven agentic workflow product for the Build with Google Gemini hackathon (PS 02).
Read the attached spec in full. Rules:
1. Follow section 3 repo layout and section 5 Pydantic contracts exactly.
2. Never hard-code model IDs; read config/models.yaml and verify IDs against current Google docs.
3. Build the demo ERP as a real web UI. The executor must never call an ERP API.
4. Every state change writes an audit event. Every step emits a WebSocket event (section 9).
5. Work phase by phase. After each phase, run its acceptance test and report results before continuing.
6. Create a make demo-up and make demo-reset target early and keep them working.
7. Ask me before changing scope; list assumptions in docs/assumptions.md.
Phase
Build
Acceptance test
P0 Foundations
GCP setup, repo, CI, config files, Firestore schema, auth stub
make demo-up deploys empty services; health checks pass
P1 Demo ERP
Section 7 app with seed data, validation, void/amend, ?ui=v2
A human can complete a goods receipt by hand; v2 renames the field
P2 Executor core
Playwright driver, hero-flow skills (ERP, Gmail, Sheets), screenshot capture, parallel contexts, idempotency
Script runs the full hero task from a JSON plan in under 45 s, three runs in a row
P3 Computer-use fallback and Verifier
Computer-use loop, verifier verdicts, cross-checks via Gmail and Sheets APIs, skill learning
With ?ui=v2, the task still completes and a new skill is saved
P4 ADK agents
Planner, Policy, Approval gate, Executor wrapper, Verifier; adk web tests; Agent Engine deploy
Text-in task (no voice) completes with correct plan, policy verdict and audit trail; correction text changes the plan version
P5 Voice
Gateway WebSocket, Live session, tools, barge-in, corrections, read-back, confidence handling, latency logging
Spoken hero task with "ruko 28" completes; voice p50 under 1 s on good network; interruption stops audio
P6 Gemini Enterprise
A2A registration, approval card, audit-by-asking, Drive-grounded policy; /manager fallback
Approval via Gemini Enterprise resumes the task; fallback page works identically
P7 Screens
S1–S6 from section 9, shared event schema, ROI tiles
A person who has never seen Bolo can follow the screen recording without narration
P8 Eval and demo hardening
25-task test set, noisy audio, run_eval.py, report, demo script rehearsals, backup recordings
Eval report generated; three consecutive clean live runs
Per-phase prompt template
Phase <N>: <name>. Implement only what the spec section <S> describes.
Deliver: code, tests, a short README section, and the acceptance-test output.
If a Google API or model ID differs from the spec, check current docs, update config, and record it in docs/assumptions.md.
Do not stub the executor, the verifier or the audit log; mock only the external systems named in the spec.
Order if time is short: P2 → P5 → P4 → P7 → P6 → P3 → P8. Never drop the verifier, the correction flow or the approval step; if time is tight, ship the /manager fallback first and Gemini Enterprise registration second.
12. Demo, metrics, economics and pitch
The 2-minute demo video (shot list)
Time
On screen
Says / does
Proves
0:00–0:12
Warehouse photo, then legacy ERP in English
Voiceover: "Our supervisors speak Hindi and Tamil. Their ERP speaks English. 10 minutes per delivery."
Problem is real
0:12–0:30
Phone + workspace + panel, noise playing
Worker: "Sharma Traders ka maal aaya hai, 25 carton, 3 damaged hain…"
Hinglish, noise, live transcript
0:30–0:40
Bolo starts talking; worker cuts in
"ruko, 25 nahi, 28 carton"
Barge-in and spoken correction; field flashes 25→28
0:40–1:05
Cursor operating ERP, Gmail draft, panel ticking
Bolo narrates briefly
Zero-integration multi-app execution
1:05–1:20
Read-back card, claim ₹12,400
Bolo: "28 carton, 3 damaged, claim 12,400 rupaye. Confirm?" Worker: "haan"
Transaction safety
1:20–1:35
Red banner; Gemini Enterprise approval card; manager taps Approve
Manager approves
Human-in-the-loop, Gemini Enterprise
1:35–1:50
Email sent, Sheets row appears, "Ho gaya"
Bolo confirms in Hindi
Completion
1:50–2:00
ROI tiles and eval report
Voiceover with measured numbers
Business value
Live demo extras (after the video, in the jury round): (1) flip ?ui=v2 and rerun to show self-healing; (2) say a muffled supplier name to trigger the low-confidence clarification; (3) repeat the same delivery to trigger the duplicate exception; (4) ask Gemini Enterprise "show every claim Bolo filed today above ₹10,000".
Test set (eval/test_set.jsonl, 25 tasks)
• 10 Hinglish, 5 Hindi, 5 Tamil or Tanglish, 5 English; half with noise mixed at about 10 dB SNR.
• Mix: 12 clean receipts, 5 with spoken corrections, 3 over-limit claims, 2 duplicates, 3 unclear or incomplete.
• Record per task: success, clarifications asked, correction applied correctly, exception correctly routed, voice latency, task time, path used (skill or computer use), cost.
• Publish the real numbers, including failures. A judge who sees honest p95 latency and a failure analysis trusts the rest.
Metrics to report (measured, never projected)
Tasks completed, automation rate, median and p95 task time vs the 10-minute manual baseline, clicks and keystrokes by worker (target zero), errors avoided (exceptions and wrong values caught before commit), language coverage, corrections handled, UI-change recovery, cost per task.
Unit economics (fill with measured values)
• Manual baseline from the deck: ₹15,000 per month operator, about 25 tasks a day → roughly ₹20–25 per task (₹15,000 ÷ 26 working days ÷ 25 tasks ≈ ₹23).
• Bolo variable cost per task = voice minutes × Live audio price + model tokens (planner, policy, verifier, computer-use calls) × token price + sandbox compute seconds × Cloud Run price. Take unit prices from Google's current pricing pages on the build day and log usage per task to compute this; do not quote "a few rupees" until the number is measured.
• Show a sensitivity table in the ROI tile: cost per task if computer use runs on 100%, 30% or 5% of steps (the skill-learning loop pushes this down over time).
• Business model: price per completed task, below the manual cost, with a margin on measured variable cost; pilot at one warehouse workflow.
Pitch story (90 seconds, one speaker)
1.  Pain: "A supervisor receives 28 cartons, 3 damaged. The ERP is English-only, the claim is an email, the log is a spreadsheet. Ten minutes, 40 clicks, and it still goes wrong."
2.  Insight: "Phone voice bots can talk but cannot work in the software. RPA works in the software but breaks and cannot listen."
3.  Solution: "Bolo listens in the worker's language and operates the company's own apps like a human assistant. No integration, no training, no typing."
4.  Proof: show the demo, then the eval numbers and the UI-change recovery.
5.  Trust: "Read-back, undo, manager approval in Gemini Enterprise, full audit."
6.  Ask: "One warehouse pilot, priced per completed task."
Bonus (UGC criterion, 10%): after each task, Bolo turns the spoken report into three outputs from the same transcript: a Hindi voice recap for the worker, an English summary for the manager, and a short WhatsApp-style message for the supplier. Show them on the S5 task detail page. Cheap to build with Gemini Flash and worth a visible slice of the score.
13. Risks and fallbacks
Risk
Likelihood
Mitigation
Computer use too slow or flaky live
High
Skill fast path for hero flow; computer use shown on the ?ui=v2 moment only; per-step action cap; pre-recorded backup clip
Whole-task latency looks bad against "sub-second"
High
Show two clocks; voice responds immediately and narrates; do not claim the task is sub-second
Gemini Enterprise registration or approval card not working in time
Medium
/manager fallback on the same API; backup recording of the Enterprise path
Live API disconnects or accent misrecognition
Medium
Session resumption; confidence gate and targeted clarification; scripted demo phrases rehearsed in the room's noise
Venue Wi-Fi
Medium
Wired or hotspot; warm services; local recorded audio replay as a last resort
Gmail send fails or lands in spam during demo
Low
Send to a controlled test inbox; verify via Sent folder API
Model ID or API surface changed
Medium
Config-only IDs; check docs on day one; log assumptions
Prompt injection from page or email content
Low
Executor treats screen text as data; domain allowlist
Cost overrun on credits ($100)
Medium
Budget alert at 50% and 80%; use Flash for verifier and policy; cache screenshots; limit noisy eval reruns
Eligibility note from the FAQ: teams are 1–4 working professionals in India and a shortlisted team gets $100 in Google Cloud credits, so keep the build lean: one tenant, one workflow, three apps, done well.
Definition of done
• Three consecutive clean live runs of the hero task, including the interruption and approval.
• One successful run after flipping ?ui=v2.
• Eval report with real success rate, latency percentiles and cost per task.
• 1–2 minute demo video recorded, plus a backup clip for every risky step.
• Architecture diagram and this spec in the submission repo.
14. Added scope from the approved story (supersedes earlier sections where different)
14.1 Challan photo reading (vision input)
• New Live tool read_challan(image_uri): calls Gemini 2.5 Flash with the challan image and returns {supplier, po_ref, invoice_qty, items[], confidence} as a Pydantic model. Results prefill TaskEntities and appear on S1 as an editable card.
• Spoken values override photo values; a mismatch (spoken 28, challan 25) is stated aloud and logged, not silently resolved. The mismatch is itself a Policy flag (quantity_mismatch).
• Damage photo: a second vision call returns a short damage description attached to the claim email. Do not let the model estimate claim value from the photo; value comes from PO price × damaged count × claim rate.
• Test set: add 5 challan images (clean, tilted, low light, Hindi and English mixed, handwritten).
14.2 Notification service (closes the manager loop)
Event
Recipient
Channel
Content
Approval needed
Manager
Web push + WhatsApp-style message
Card summary and deep link to approval
No decision in 10 min
Manager
Push + SMS
Reminder
No decision in 30 min
Backup approver
Push
Escalation; worker told "approval pending"
Decision made
Worker
Push + spoken line next time the app is open or immediately if a session is live
"Priya ne approve kiya, claim bheja gaya"
Task failed or undone
Worker and manager
Push
Reason and next step
Daily 8 am
Manager
Push + email
Digest (14.3)
• Implement as a notifier module in the gateway with a Notification interface and two adapters: Web Push (FCM) built for real, and WhatsApp as an adapter with a sandbox or simulated provider. WhatsApp Business messaging needs provider approval and templates, so in the demo show the message in a phone-frame mock and say so; do not claim live WhatsApp delivery unless you actually have it.
• Reminders and escalation run as Cloud Tasks scheduled at approval creation and cancelled on decision. Store state in notifications/{id} (task, recipient, channel, status, sent_at, acked_at) and write audit events.
• Add Notifier as a step in the ADK workflow after ApprovalGate requests and after completion; it is a tool the Approval agent calls, not a model decision.
14.3 Morning digest and supplier scorecard
• Cloud Scheduler (8:00 IST) triggers a job that queries Firestore (parameterised) for the previous day: tasks completed, exceptions, claims sent and value, pending approvals, median task time.
• Gemini 2.5 Flash writes a 5-line summary in English with an optional Hindi version from the structured numbers only; it must not add facts.
• Supplier scorecard tile on S5: per supplier, damage rate (damaged ÷ received), claim value, approvals pending, average days to claim. Sorted by damage rate; computed from tasks data with a plain query, no model.
• Gemini Enterprise "audit by asking" must also answer "which supplier has the highest damage rate this week?" from the same query tool.
14.4 Data model and tool changes
• Add collections: notifications/{id}, digests/{date}, supplier_stats/{supplier} (updated on task completion).
• Add Live tool read_challan; add quantity_mismatch to policies.yaml (flag when spoken and challan quantities differ).
• Add events to the shared WebSocket schema: challan_read, notification, escalation.
14.5 Screens: revised order and additions
Order
Screen
Change
1
S1 Worker phone
Design first. States: idle, challan capture, listening, interruption and correction, clarification, read-back, working, awaiting approval, done. Camera button prominent, large type, dark-on-light for outdoor glare
2
S4 Manager phone
Notification, approval card, decision confirmation, reminder state, digest view
3
S2 Live workspace and S3 Agent panel
Add notification timeline entries (sent, reminded, escalated, decided) and a "human involved" marker
4
S5 Audit, ROI and Supplier scorecard
Scorecard tile and digest preview added
5
S6 Eval report
Add challan extraction accuracy
14.6 Revised phase order (replaces the table in section 11 where different)
Phase
Build
Acceptance test
P0
Foundations (unchanged)
As before
P1
Demo ERP (unchanged)
As before
P2
Executor core (unchanged)
As before
P3
Verifier and computer-use fallback (unchanged)
As before
P4
ADK agents (unchanged)
As before
P5
Voice plus read_challan
Photo prefills fields; spoken correction overrides; mismatch spoken aloud
P5B
Notification service
Approval push arrives; unanswered approval produces reminder then escalation; worker receives the result
P6
Gemini Enterprise (unchanged)
As before
P6B
Digest and supplier scorecard
Scheduler produces a digest from real task data; scorecard matches a hand calculation
P7
Screens in the order of 14.5
Silent screen recording is understandable without narration
P8
Eval and demo hardening
Includes challan set and notification timing
If time is short, cut in this order: WhatsApp adapter (keep the phone-frame mock), supplier scorecard, Hindi digest, challan handwritten test. Never cut: correction flow, read-back, approval, verifier, web push to the manager.
14.7 Demo script changes
• 0:12–0:30: start with the challan photo scan, then the Hinglish speech with noise.
• 1:20–1:35: show the push notification landing on the manager phone, then the approval card, then the green banner on the workspace.
• 1:35–1:50: worker phone shows the spoken and pushed result.
• After the video (live round): show the 10-minute reminder and escalation using a shortened timer, and the supplier scorecard.
• Pitch line to add: "The manager never opens an ERP. She gets one card, one tap, and a morning digest."
14.8 Honest scope statement for the pitch
Bolo automates the documentation after goods arrive: receipt entry, claim email, shortage log and approval. It does not count cartons, negotiate with suppliers or collect the refund, and it targets web-based ERPs. Say this on stage; it builds trust and pre-empts the obvious jury question.
15. Minimal demo scope: three screens only (supersedes sections 9, 14.3 and 14.5)
Rule: show only what a judge needs to believe the story. Anything internal stays in the backend and is shown only if a judge asks. The backend still records audit, cost and traces, because the numbers and the answers to jury questions come from them.
The three screens
#
Screen
Who sees it
What it shows
A
Worker phone
Judges (docked left)
Mic button with listening / speaking states; live transcript bubbles with the interruption visible; challan photo card; confidence chip only when audio is unclear; read-back card with ₹ amount; final "Ho gaya" with receipt number
B
Judge view: live workspace + agent panel (one screen)
Judges
Streamed ERP, Gmail and Sheets tabs with the cursor and the corrected field flashing; right-hand step list with status icons and per-step time; two clocks (voice latency, task time); one red "Human approval required" banner during the wait; one "UI changed, Bolo adapted" toast
C
Manager phone
Judges (docked right)
Push notification, then the approval card (supplier, photo, ₹ claim, SOP reason) with Approve and Reject; confirmation state
Layout: one 1920×1080 recording: worker phone left, judge view centre, manager phone right. No navigation, no menus, no login screens on camera.
Agent panel contents (keep it this short): step list with ticks and timings; correction line ("heard: ruko, 28 → Cartons 25→28"); policy line with one SOP citation; the two clocks. Nothing else.
Not built as screens (cut or moved)
Previously planned
Now
S5 Audit and ROI dashboard
One end card (a slide or overlay) with measured numbers: task time, clicks saved, success rate, cost per task
S6 Eval report
A table in the README and one slide; not a UI
Supplier scorecard, morning digest
Roadmap slide only; remove phase P6B from the build
Notification timeline UI
The push on screen C is enough; reminder and escalation exist in the backend and are mentioned in the pitch
Audit by asking
Keep as a 10-second moment using Gemini Enterprise's own interface, so no custom screen is needed; this supports the Gemini Enterprise score
The demo in six beats (about 2 minutes)
1.  Challan photo scan, then Hinglish speech over factory noise (screen A).
2.  "ruko, 28 carton": Bolo stops, the field flashes 25 → 28 (A and B).
3.  Read-back and "haan"; cursor works ERP, Gmail, Sheets with step timings (A and B).
4.  Claim above ₹10,000: red banner, push to manager, Approve (B and C).
5.  "Ho gaya" and the receipt number (A).
6.  Live round only: flip ?ui=v2 and rerun, then ask Gemini Enterprise for today's high-value claims.
Build-plan effect
• Remove phase P6B (digest and scorecard). Shrink P7 to three screens. Keep P5B but build web push only; the WhatsApp adapter becomes a roadmap item.
• Time saved goes into reliability: three clean consecutive runs, the ?ui=v2 recovery, and noisy-audio rehearsal.
• Do not remove: correction flow, read-back, approval, verifier, audit log, cost meter. They are invisible but they produce the proof and the numbers.