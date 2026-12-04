# Bolo — 2-minute technical demo (screen only, no people, no dramatization)

Principle: every second shows the real system or how it is built. No actors, no stock footage, no AI-generated scenes, no music-led montage. The voice you hear is the worker's microphone and Bolo's live Gemini audio, plus a short technical narration.

Total: 1:58. Record at 1920×1080. Everything except the diagram and the results table is live screen capture.

## Structure

| # | Time | What is on screen | Narration (calm, technical) | What it proves |
|---|---|---|---|---|
| 1 | 0:00–0:08 | Plain text card: "Task: record a delivery with 3 damaged cartons — goods receipt in an English-only ERP, damage claim email, shortage row in a sheet, manager approval above ₹10,000." | "The task: one delivery, three systems, one approval — driven only by voice in Hinglish." | Defines the problem precisely |
| 2 | 0:08–0:22 | Architecture diagram, built up in 4 steps (see below) | "The phone streams audio to Gemini Live. Live calls Bolo's tools. ADK agents plan and check policy. A Playwright executor operates the real web apps, with Gemini computer use as fallback. State and audit go to Firestore. All on Cloud Run." | Shows the agent design (25% criterion) |
| 3 | 0:22–1:20 | **Live run, one continuous take** on `/demo`: worker phone · live workspace with step list and clocks · manager phone. Small text labels added in the editor point at what is happening (list below) | Narration only at the labelled moments; otherwise the live audio | End-to-end execution, voice, correction, approval |
| 4 | 1:20–1:36 | **UI change**: the ERP field is renamed (`?ui=v2`). Recorded skill fails → Gemini computer use takes over (cursor + model intent shown) → step done. Cut to a second run: "learned skill", receipt step ~3 s | "When the screen changes, the recorded step fails. Gemini computer use reads the screenshot and completes the form; Bolo stores the action trace and replays it next time without model calls." | Self-healing, Gemini computer use |
| 5 | 1:36–1:48 | Measured results table (from docs/submission.md), then 3 s of the Firestore audit records for this task | "Measured on the deployed service: voice reply p50 2.8 seconds, task completed in under 3 seconds when warm, 3 of 3 runs; every step is in the audit log." | Honest, measured numbers |
| 6 | 1:48–1:58 | Text card: stack and scope. "Gemini Live API · Gemini computer use · ADK · Vertex AI · Firestore · Cloud Run. Scope: documentation after goods arrive; ERP is a demo web app; Gmail and Sheets are mock web apps in this prototype." | "Bolo operates existing web apps by voice. No API integration." | Trust: says what is simulated |

## Scene 2: architecture diagram (build in 4 steps, ~3.5 s each)

Make it in the editor or as one slide with appear animations. Boxes and arrows only, no clip art.

1. `Phone (mic, camera)` → `Cloud Run gateway (WebSocket)` → `Gemini Live API (native audio, barge-in)`
2. `Gemini Live` → tool calls `submit_task · apply_correction · confirm` → `ADK agents: Planner · Policy (SOP-7) · Approval gate · Verifier`
3. `Executor (Playwright)` → `ERP · Gmail · Sheets` (real web UIs); dashed box `Gemini computer use (fallback on UI change)` → `Learned skills`
4. `Firestore (state, audit, skills)` · `Manager approval (/manager, A2A card for Gemini Enterprise)`

## Scene 3: live run shot list (0:22–1:20)

Setup:
- Chrome full screen on the deployed `/demo`; manager signed in with the PIN beforehand.
- Headphones (prevents echo); a phone playing low warehouse noise near the mic, so noise robustness is real.
- OBS: screen + microphone + system audio (Bolo's voice).
- One warm-up run, then reload and record. Keep the take unbroken; trim only idle seconds outside the measured clocks.

| Clip time | Action | Editor label (small, bottom-left, 2–3 s) |
|---|---|---|
| 0:00 | Tap the mic; Bolo greets by voice | "Gemini Live session (native audio)" |
| 0:05 | Upload the challan photo; Bolo reads supplier, PO, quantity aloud | "Gemini vision: challan → supplier, PO, qty" |
| 0:14 | Upload the damaged-box photo | "Photo validated and attached to claim" |
| 0:20 | Say: "Sharma Traders ka maal aaya hai, pachees carton, teen damaged hain" | "Tool call: submit_task" (the judge panel shows it too) |
| 0:27 | Interrupt Bolo mid read-back: "Ruko, pachees nahi, atthaees carton" | "Barge-in → apply_correction (cartons 25 → 28), plan v2" |
| 0:35 | Say: "Haan, theek hai" | "Explicit confirmation — nothing written before this" |
| 0:38 | Steps tick: receipt, photo, claim draft; red banner | "Executor operating ERP + Gmail · per-step timings" / "Policy SOP-7: claim ₹12,600 > ₹10,000 → approval" |
| 0:48 | Manager phone: Approve | "Human in the loop" |
| 0:52 | Claim sent, Sheets row, Bolo speaks "Ho gaya…" | "Outcome spoken back to the worker" |
| 0:56 | Hold 2 s on the completed step list and both clocks | "Voice latency · task time (measured live)" |

Subtitles: English translation under every Hinglish line (worker and Bolo).

## Scene 4: UI change (1:20–1:36)

Record separately beforehand:
- Take A: `/demo?ui=v2` on a fresh skill (first time). Capture the moment the step shows "Gemini computer use", the red cursor moving across fields, and the intent text. Cut to the completed step (show its real duration in the label, e.g. "60–90 s, 8 model actions").
- Take B: the next run on `?ui=v2`: the step shows "learned skill", ~3 s.

## Scene 5: results table (use only measured values)

| Measured on Cloud Run (asia-south1) | Result |
|---|---|
| Hero task, 3 runs | 3/3 completed, 2.6–2.9 s end to end (warm) |
| Voice reply latency (end of speech → first audio), 10 dB SNR noise | p50 2.8 s, p95 3.9 s |
| Barge-in during read-back | Bolo stopped in 2/2 interruptions |
| Changed UI, learned skill replay | receipt step 3.0 s, no model calls |
| Changed UI, first time (Gemini computer use, local) | 8–10 actions, 60–90 s |

Re-measure on demo day and update if numbers change.

## Rules
- No people, no stock or AI-generated footage, no hype music. Optional quiet background tone under scenes 1, 2, 5, 6 only.
- Never speed up footage that shows a clock or a latency number.
- Under 2:00. Export 1080p MP4; upload unlisted to YouTube.
- Make sure the recorded build actually shows the flow above (the UI is being changed in uncommitted work; record from the version you will submit).
