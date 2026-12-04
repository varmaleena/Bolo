# Bolo technical demo — Google Flow prompts and voiceover

Read first:
- **Only the backgrounds and transitions are generated in Flow.** The product footage (scenes 3 and 4) must be real screen recordings. A generated product demo would be a fake demo, and judges check.
- **Veo cannot render exact text or diagrams reliably.** Generate textless motion in Flow, then type the exact words, boxes and numbers on top in your editor (CapCut, DaVinci Resolve, Canva). Every prompt below says "no text" for that reason.
- **No people** in any prompt. Settings: 16:9, 1080p, 8 seconds, audio off (you add the voiceover and a quiet tone yourself).
- Keep one visual style across all clips: dark navy background (#0B1220), thin electric-blue (#3B82F6) and soft green (#22C55E) lines, clean flat technical look.

## Timeline

| # | Time | Source | Visual | Voiceover |
|---|---|---|---|---|
| 1 | 0:00–0:08 | Flow clip A + text overlay | Problem card | VO-1 |
| 2 | 0:08–0:24 | Flow clips B1 + B2 + diagram overlay | Architecture | VO-2 |
| 3 | 0:24–1:20 | **Screen recording** (live `/demo`) | End-to-end run | live audio + VO-3 cues |
| 4 | 1:20–1:36 | **Screen recording** (`/demo?ui=v2`) + Flow clip C as a 1 s transition | Self-healing UI | VO-4 |
| 5 | 1:36–1:48 | Flow clip D + table overlay | Measured results | VO-5 |
| 6 | 1:48–1:58 | Flow clip E + text overlay | Stack and scope | VO-6 |

## Flow prompts

**Clip A — problem card background (scene 1)**
> Minimal abstract technical animation on a dark navy background. Three flat translucent rectangles representing software windows slowly slide into a row from the left, each outlined with thin electric-blue lines. A soft green audio waveform line pulses along the bottom edge of the frame from left to right. Subtle grid in the background, gentle parallax, smooth slow motion, flat vector style, high contrast, cinematic lighting. No text, no letters, no logos, no people, no hands.

**Clip B1 — architecture build, part 1 (scene 2, 0:08–0:16)**
> Clean animated node graph on a dark navy background. Starting from the left, a small glowing circle appears, then a thin electric-blue line draws itself to the right into a rounded rectangle, then into a second larger rounded rectangle with a softly pulsing outline. Small light particles travel along the connecting lines from left to right, like data packets. Flat 2D vector style, isometric-free, centered composition with empty space for labels. Slow, precise, technical. No text, no letters, no icons, no logos, no people.

**Clip B2 — architecture build, part 2 (scene 2, 0:16–0:24)**
> Continuation of a technical node graph on a dark navy background. From a central rounded rectangle, four thin electric-blue lines branch downward into four smaller rounded rectangles arranged in a row; then three lines continue right into three window-shaped rectangles. A dashed green line loops from the window rectangles back into a small rounded box below, like a feedback path. A wide flat rectangle fades in along the bottom as a base layer. Light particles flow along all lines. Flat 2D vector style, slow and precise, empty space inside boxes for labels. No text, no letters, no icons, no logos, no people.

**Clip C — transition into the UI-change scene (scene 4, 1 s used)**
> A flat software window outline on a dark navy background; one horizontal field inside it flickers and shifts position slightly, then a thin green scanning line sweeps top to bottom across the window and the field glows green. Flat 2D vector style, quick and crisp. No text, no letters, no people.

**Clip D — results background (scene 5)**
> Dark navy background with a subtle moving grid. Soft electric-blue horizontal bars grow slowly from the left like an abstract bar chart, with a faint green line graph gently drawing itself above them. Very calm motion, lots of empty space in the center for an overlaid table, flat vector style. No numbers, no text, no letters, no logos, no people.

**Clip E — closing background (scene 6)**
> Dark navy background. A soft green audio waveform in the center slowly settles into a straight calm line, while faint electric-blue connection lines in the background fade out. Minimal, calm, flat vector style, centered composition with space for text. No text, no letters, no logos, no people.

If a clip shows stray letters or shapes that look like text, regenerate it, or blur and darken it under your overlay.

## Overlays to type in the editor

**Scene 1 (on clip A)**
- Title: "One delivery. Three systems. One approval. Voice only."
- Line: "Goods receipt in an English-only ERP · damage claim email · shortage row in a sheet · manager approval above ₹10,000"

**Scene 2 (on clips B1 + B2), labels appear as each box draws**
- B1: "Phone (mic · camera)" → "Cloud Run gateway (WebSocket)" → "Gemini Live API — native audio, barge-in"
- B2 top branch label: "tool calls: submit_task · apply_correction · confirm"
- Four boxes: "Planner" · "Policy (SOP-7)" · "Approval gate" · "Verifier"
- Three windows: "ERP" · "Gmail" · "Sheets" with caption "Playwright executor — real web UIs, no APIs"
- Dashed loop box: "Gemini computer use → learned skills"
- Base layer: "Firestore — state · audit · skills"

**Scene 3 (screen recording) labels, 2–3 s each, bottom-left**
"Gemini Live session (native audio)" · "Gemini vision: challan → supplier, PO, qty" · "Photo validated and attached to claim" · "Tool call: submit_task" · "Barge-in → apply_correction (25 → 28), plan v2" · "Explicit confirmation — nothing written before this" · "Policy SOP-7: ₹12,600 > ₹10,000 → approval" · "Human in the loop" · "Outcome spoken back to the worker"
Plus English subtitles under every Hinglish line.

**Scene 4 labels**
"Field renamed in the ERP" · "Recorded step failed → Gemini computer use (screenshot → action)" · "Action trace saved as a skill" · "Next run: learned skill, 3.0 s, no model calls"

**Scene 5 table (on clip D) — measured values only**
| Measured on Cloud Run (asia-south1) | Result |
|---|---|
| Hero task, 3 runs | 3/3 completed · 2.6–2.9 s (warm) |
| Voice reply, 10 dB SNR noise | p50 2.8 s · p95 3.9 s |
| Barge-in during read-back | stopped 2/2 |
| Changed UI, learned skill | 3.0 s · no model calls |
| Changed UI, first time (computer use) | 8–10 actions · 60–90 s |

**Scene 6 (on clip E)**
- "Gemini Live API · Gemini computer use · ADK · Vertex AI · Firestore · Cloud Run"
- "Scope: paperwork after goods arrive. Prototype uses a demo ERP and mock Gmail/Sheets."
- "Team AgentForge"

## Voiceover (about 210 words, calm and technical)

Record it yourself, or generate it with a text-to-speech voice (for example Gemini text-to-speech in Google AI Studio, voice "Charon" or "Kore", speaking rate normal). Leave scene 3 mostly to the live audio.

**VO-1 (0:00–0:08)**
"The task: record a delivery with three damaged cartons — across an English-only ERP, an email client and a spreadsheet — using only voice, in Hinglish."

**VO-2 (0:08–0:24)**
"The phone streams audio to the Gemini Live API through a Cloud Run gateway. Gemini Live talks to the worker and calls Bolo's tools. ADK agents plan the steps, check company policy and wait for approval when needed. A Playwright executor operates the real web interfaces, with Gemini computer use as a fallback. State and audit are stored in Firestore."

**VO-3 (scene 3, short cues only)**
- 0:24 "A live run on the deployed service."
- after the interruption (about 0:52) "The worker interrupts; only the corrected field changes."
- at the approval banner (about 1:04) "The claim is above the policy limit, so it waits for the manager."
- at the end (about 1:16) "Completed, and confirmed back to the worker by voice."

**VO-4 (1:20–1:36)**
"Now a field in the ERP is renamed. The recorded step fails, and Gemini computer use reads the screenshot and completes the form. Bolo saves that action trace, so the next run replays it in three seconds without calling a model."

**VO-5 (1:36–1:48)**
"Measured on the deployed service: voice replies in about two point eight seconds under background noise, and the full task completes in under three seconds once warm. Every step is written to the audit log."

**VO-6 (1:48–1:58)**
"Bolo operates the software a company already has, by voice. No API integration."

## Assembly checklist
1. Generate clips A, B1, B2, C, D, E in Flow (regenerate any that show letters).
2. Record scene 3 (one take) and scene 4 (two takes) from the deployed app — headphones on, low warehouse noise near the mic.
3. Record or generate the voiceover lines; place them at the times above.
4. Add overlays, labels and subtitles; keep text large enough to read on a laptop.
5. Never speed up footage showing a clock or latency number. Total under 2:00.
6. Export 1080p MP4, upload unlisted to YouTube.
