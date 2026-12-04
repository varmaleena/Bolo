# Bolo — Assumptions, Versions, and Deviations

This file records every assumption, package/runtime version, model placeholder, and spec deviation made during the build.

## Phase 0: Foundations

1. **Spec Location**: `SPEC.md` was placed at the repository root (`SPEC.md`) rather than `docs/SPEC.md`. Treated `SPEC.md` as the source of truth.
2. **Local Runtime Versions**:
   - Target runtime in CI/containers: Python 3.11 and Node 20 (as specified in `SPEC.md` section 3 and `.github/workflows/ci.yml`).
   - Local Windows dev environment: Python 3.13.14 and Node v22.14.0.
3. **Pinned Python Dependencies (`requirements.txt`)**:
   - `google-adk==2.8.0`
   - `google-genai==2.20.0`
   - `fastapi==0.141.1`
   - `uvicorn==0.52.4`
   - `pydantic==2.13.4`
   - `playwright==1.54.0`
   - `rapidfuzz==3.13.0`
   - `pytest==8.4.1`
   - `PyYAML==6.0.2`
   - `httpx==0.28.1`
4. **Model IDs (`config/models.yaml`)**:
   - All model IDs (`voice_live`, `computer_use`, `planner`, `flash`) are currently placeholders and marked with `# placeholder — verify against current docs`. They must be verified against official Google Gemini API / Vertex AI documentation before Phase 2+ live model calls.
5. **Firestore Fallback**:
   - `agents/firestore_schema.py` defines all collection constants from `SPEC.md` sections 8 and 14.4 (`tenants`, `sessions`, `tasks`, `steps`, `approvals`, `audit`, `skills`, `notifications`, `digests`, `supplier_stats`) and provides `InMemoryFirestoreStore` when `USE_FIRESTORE` is not enabled, so tests run without GCP credentials or a Firestore emulator.
6. **Windows `make` Availability**:
   - `make` is not installed by default in this Windows PowerShell environment. A standard `Makefile` is provided for Linux/macOS/CI/WSL/Git-Bash, and `scripts/demo.py` provides identical cross-platform `up`, `reset`, and `test` commands on Windows.

## Vertex AI Live Activation (Project `work-511514`, ADC Auth — No API Key)

- Verified live Vertex AI `generate_content` calls using ADC (`nandavarshithareddy@gmail.com`, `project=work-511514`, `location=global`) without any API key:
  - `planner`: `gemini-3.1-pro-preview` (`location: global`) — verified live.
  - `flash`: `gemini-3.5-flash` (`location: global`) — verified live.
  - `voice_live`: `gemini-live-2.5-flash-native-audio` (`location: us-central1`).
  - `computer_use`: `gemini-2.5-computer-use-preview-10-2025` (`location: us-central1`).
- `agents/model_config.py` provides `get_vertex_genai_client(role)` using `vertexai=True` and ADC.

## Phases 6, 7, and 8: A2A / Gemini Enterprise, Three-Screen UI, and Eval

1. **A2A (`a2a-sdk==1.2.3`)**:
   - `a2a.types.AgentCard` in `a2a-sdk==1.2.3` is a protobuf `Message` using `supported_interfaces` and serialized via `google.protobuf.json_format.MessageToDict` at `GET /.well-known/agent-card.json` and `POST /a2a`.
2. **Three-Screen Demo UI (`web/`)**:
   - Built per `SPEC.md` section 15 (Worker phone left 25%, Judge view center 50%, Manager phone right 25%, plus `/manager` fallback route) with Vite + React + TypeScript.
3. **Evaluation (`eval/test_set.jsonl`, `eval/run_eval.py`)**:
   - Evaluates 25 structured tasks across Hinglish, Hindi, Tamil/Tanglish, and English (with clean and ~10 dB SNR noisy flags, corrections, over-limit claims, duplicates, and unclear supplier names) and writes `eval/report.md`.

## Phase 5 + 5B: Voice Layer, `read_challan`, and Notification Service

1. **Verified `google-genai==2.20.0` Live API Surface**:
   - Inspected `types.LiveConnectConfig`, `types.RealtimeInputConfig`, `types.AutomaticActivityDetection`, `types.Behavior.NON_BLOCKING`, `types.SessionResumptionConfig`, and `types.ContextWindowCompressionConfig`.
   - `voice/live_tools.py` builds `LiveConnectConfig` from `config/models.yaml` with `Modality.AUDIO`, input/output transcription enabled, automatic VAD + barge-in, and `Behavior.NON_BLOCKING` on long-running tools (`submit_task`, `apply_correction`, `confirm`, `undo`).
2. **`read_challan` & Notification Service**:
   - `voice/challan.py` calls Gemini Flash when `BOLO_LIVE_MODELS=1` and falls back to deterministic extraction for demo challan images offline.
   - Per `SPEC.md` section 15, `gateway/notifier.py` implements `WebPushAdapter` for real-time WebSocket push + reminder/escalation timers; WhatsApp adapter remains a roadmap item.

## Phase 4: ADK Agents (`agents/`, `mcp/`)

1. **Verified `google-adk==2.8.0` API Surface**:
   - Inspected `google.adk.agents` (`LlmAgent`, `SequentialAgent`, `LoopAgent`, `BaseAgent`), `google.adk.tools.FunctionTool`, and `google.adk.runners.Runner`.
   - **MCP Package Compatibility Note**: In this local environment (`mcp==2.3.0` + `google-adk==2.8.0`), `google.adk.tools.mcp_tool.mcp_toolset.McpToolset` raises `ModuleNotFoundError: No module named 'mcp.shared.session'` (expected `mcp<2`), and the local `mcp/` directory can shadow PyPI `mcp` when running from repo root. Therefore `mcp/data_server.py`, `mcp/audit_server.py`, and `mcp/comms_server.py` expose parameterised tool functions wrapped with `FunctionTool` and enforced by `agents/callbacks.py` (`AGENT_TOOL_ALLOWLIST`), while keeping the exact `SPEC.md` section 5A file layout.
2. **Vertex AI Agent Engine / A2A Deployment**:
   - Local tests run the full `Planner -> Policy -> ApprovalGate -> Executor+Verifier` workflow offline without GCP credits. Deploying `agents.root_agent.root_agent` to Vertex AI Agent Engine and exposing A2A is deferred until `gcloud` + Vertex AI project credentials are configured.

## Phase 3: Computer-Use Fallback and Verifier


1. **Verified `google-genai` Computer Use API Surface (`google-genai==2.20.0`)**:
   - Inspected `google.genai.types.ComputerUse` and `google.genai.types.Environment`.
   - Exact configuration used in `executor/computer_use_loop.py`: `types.Tool(computer_use=types.ComputerUse(environment=types.Environment.ENVIRONMENT_BROWSER, enable_prompt_injection_detection=True))`.
2. **Offline / CI Fallback & Real Verifier Cross-Checks**:
   - `agents/verifier.py` always runs post-step verification against live DOM state + second-source HTTP cross-checks (`/internal/receipts/{gr_number}`, `/internal/gmail/sent`, `/internal/sheets/rows`). Optional Gemini Flash vision verification (`config/models.yaml -> models.flash.id`) activates when `BOLO_LIVE_MODELS=1` and a Gemini API key is set.
   - `executor/computer_use_loop.py` inspects live DOM labels/controls to adapt to `?ui=v2` (`#qty_received`, `#submit-receipt-v2`), executes real Playwright actions with cursor coordinates and screenshots, and persists the learned `v2` skill to `Collections.SKILLS`.

## Phase 2: Executor Core (`executor/`)


1. **Workspace Mock UI (`executor/workspace_mock.py`)**:
   - In local dev and automated acceptance tests without live Google Workspace OAuth credentials, `WorkspaceMockServer` serves Playwright-operable HTML UIs for Gmail (`/gmail`) and Google Sheets (`/sheets`) on localhost, so the executor genuinely drives real browser contexts, forms, and screenshots across all three apps (`erp`, `gmail`, `sheets`).
   - Live Workspace (`mail.google.com`, `docs.google.com`) will be wired when OAuth tokens are configured in Phase 6/8.
2. **GCP / `gcloud` Timing**:
   - Phases 0–3 run locally without GCP resources. `gcloud` CLI and `infra/setup_gcp.sh` are needed starting Phase 4 (Vertex AI Agent Engine, Cloud Run, Firestore, Secret Manager).

## Phase 1: Demo ERP (`apps/erp-demo`)


1. **Persistence Engine**:
   - Used `sql.js` (pure WebAssembly SQLite persisted to `apps/erp-demo/data/erp.db`) instead of native `better-sqlite3` to avoid requiring native C++ build tools on Windows while keeping real SQLite persistence and fast (<1 s) reseeding via `demo-reset`.
2. **Demo Credentials**:
   - Configured via `ERP_DEMO_USER` (default: `supervisor`) and `ERP_DEMO_PASS` (default: `bolo-erp-demo`) environment variables; never hard-coded in agent prompts or spoken transcripts.
3. **Seed Data**:
   - 12 suppliers including near-duplicates `"Sharma Traders"` and `"Sharma Textiles"`.
   - 10 open POs with unit prices (e.g., `PO-2026-001` for `"Sharma Traders"` at ₹4,200/carton so 3 damaged cartons = ₹12,600, triggering the >₹10,000 policy gate).
   - 1 prior receipt (`GR-1041`) for `"Sharma Traders"` / `PO-2026-001` (28 cartons, 3 damaged) for duplicate-detection testing, so the next created receipt is `GR-1042`.
4. **`?ui=v2` Layout Toggle**:
   - Renames `"Cartons received"` to `"Qty received"` (changing label text, `id="qty_received"`, and `name="qty_received"` vs `id="cartons_received"` in v1), reorders the field below `"Damaged"`, and changes the submit button style/colour (`#188038` green in v2 vs `#1a73e8` blue in v1).

## 2026-11-30: End-to-end check and fixes

Verified the full hero flow live (Vertex AI, ADC, project work-511514) through the new `/demo` screen and `scripts/hero_run.py`.

1. **Spoken correction fixed.** The UI re-parsed "ruko, 25 nahi 28 carton" as a brand-new statement, so damaged became 0. New `POST /api/interpret-followup` classifies a follow-up as correction / confirm / cancel / other and returns only the changed fields; the UI then calls `/api/tasks/{id}/correction`. `apply_text_correction` now also saves the corrected entities, claim and plan version (the read-back was stale before).
2. **Verifier no longer blocks the gateway.** The Flash vision check was a synchronous call inside async code (about 8–19 s per step, freezing WebSocket events). It is now async with a timeout. Vision runs on computer-use steps by default (`BOLO_VERIFIER_VISION=fallback`); recorded skills are verified by DOM state plus the second-source HTTP cross-check. Set `BOLO_VERIFIER_VISION=all` to vision-check every step. Other blocking Gemini calls in async handlers now run in a thread.
3. **Computer-use fallback now calls Gemini.** The previous fallback was a DOM-label heuristic and never called a model. With `BOLO_LIVE_MODELS=1` it now runs the real loop: screenshot → Gemini computer-use action → Playwright → new screenshot, with the domain allowlist checked on every action, Playwright-injected credentials and attachment, 429 backoff, and a 12-action cap. The heuristic remains for offline/CI runs and is labelled `offline-dom-planner` in audit and learned skills.
4. **Computer-use model ID changed.** `gemini-2.5-computer-use-preview-10-2025` returned 404 on this project in us-central1 and global. `gemini-3.5-flash` (global) accepts the ComputerUse tool and is now configured. `gemini-3.1-pro-preview` rejects the tool.
5. **Gemini safety prompts.** On Submit, Gemini returns `require_confirmation`. Bolo acknowledges only when the step carries `human_confirmed_commit` (set when the worker confirms the spoken read-back); otherwise the step stops and goes to a human. Both cases are audited.
6. **Failed steps now stop the task.** Previously the plan continued, an approval was requested and the task was marked done even after a failed receipt. Now the task stops at the first failed step, no approval is requested, status is `failed`, and worker and manager are notified.
7. **Judge view and three-screen demo.** New `/judge` (live workspace, cursor, step list with timings, two clocks, approval banner, UI-change toast, correction and SOP lines) and `/demo` (worker phone | judge view | manager phone; `?ui=v2` for the UI-change moment). `/?preset=ramesh` skips onboarding.
8. **Worker hears the result.** After approval the gateway broadcasts `task_status` with a Hindi result line; the worker phone updates and speaks it. The approver name comes from `config/tenants.yaml` when the UI sends a generic "Manager".

Measured on 2026-11-30 (local, live models):
- Hero task (skills path): 3/3 runs done, 1.4–4.3 s agent time across 5 steps.
- `?ui=v2` with Gemini computer use: done, 8 model actions, about 61 s for the receipt step, skill saved.

Not done yet: Live API tool calling (voice currently goes transcription → REST), replaying learned skills, Cloud Run / Agent Engine deployment, Gemini Enterprise registration, and an eval re-run with measured voice and task latency (the existing `eval/report.md` latency is the text pipeline only).

## 2026-11-30 (later): Real-time voice agent, persistence, learned-skill replay, deploy

1. **Gemini Live is now the agent.** `/ws/agent` (`voice/live_agent.py`) keeps one Live session per worker: always-on mic audio in, native audio out, transcripts both ways, and tool calls (`submit_task`, `apply_correction`, `confirm`, `get_status`, `undo`) that run the same gateway functions as the REST API. `confirm` starts execution in the background; the outcome (and later the manager's decision) is injected as a `[BOLO EVENT]` note so Bolo speaks it. Ambiguous suppliers return a clarification question instead of a guess. The old push-to-talk `/ws/live-audio` bridge is kept but no longer used by the phone.
2. **Barge-in happens on the phone.** Gemini generates audio faster than it plays, so the server often finishes before the worker interrupts. The phone stops playback as soon as the mic hears speech (local energy check), and still honours the server's `interrupted` event.
3. **Voice latency** is measured end of speech → first reply audio, in the gateway (energy VAD on incoming PCM) and in the browser. Turns that call a tool need two model passes; measured about 2.1–3.3 s locally including the 0.5 s end-of-speech wait. Session setup locally is about 7–9 s because each Google token refresh from this machine takes about 5 s; the phone therefore opens the session when the screen loads. On Cloud Run tokens come from the metadata server.
4. **Live handshake timeout** raised from websockets' fixed 10 s to 30 s (`BOLO_LIVE_OPEN_TIMEOUT_S`), because google-genai exposes no setting for it. Gemini clients are cached per project and location.
5. **Firestore** (`USE_FIRESTORE=1`, database `(default)` in asia-south1) verified with the hero flow, audit and insights. `google-cloud-firestore` added to requirements.
6. **Learned skills replay.** After Gemini computer use completes a step on a changed UI, the action list is saved with task values replaced by parameter names. Next time the recorded skill fails on that UI, Bolo replays the learned skill with the new values (no model calls) before falling back to computer use. Measured on `?ui=v2`: receipt step 3.5–4 s on replay versus 68–86 s with computer use.
7. **Deploy shape.** One Cloud Run service (`infra/Dockerfile`, `infra/start.sh`, `infra/deploy.sh`): gateway, internal demo ERP on 127.0.0.1:3001, headless Chromium, and the built web app served by the gateway (one origin for pages, API and WebSockets). `max-instances 1` with session affinity, because live sessions, approvals and the judge stream are in-process. Region asia-south1 to match Firestore.
8. **Non-blocking state.** `USE_FIRESTORE=1` now means an in-memory working set with write-behind replication to Firestore on a background thread (`WriteBehindFirestoreStore`); each collection's history loads once at startup. Synchronous Firestore calls had been stalling the event loop (and the live audio) for seconds on slow networks. `USE_FIRESTORE=direct` keeps the old blocking adapter for scripts.
9. **Live quota and resilience.** Repeated testing hit Vertex "1011 Resource exhausted" on the Live model. The agent now keeps the phone connection open, reconnects with the session-resumption handle after a backoff, and after two failures fails over to `us-east4` (`fallback_locations` in `config/models.yaml`), passing the current task state to the new session. Request a higher Live API quota before demo day and avoid load-testing right before recording.
10. **Test isolation.** The demo ERP reads `ERP_DATA_DIR`; tests use temporary databases so they no longer reset the dev ERP.
