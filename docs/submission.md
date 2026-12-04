# Bolo — prototype submission notes (Build with Google Gemini, PS 02)

Team AgentForge · Team leader: Dummani Leena Varma

## One line
A warehouse supervisor talks to Bolo in Hinglish, Tamil or Hindi; Bolo operates the company's existing ERP, email and spreadsheet like a human assistant, asks the manager to approve exceptions, and confirms by voice. No API integration, no typing.

## What is real and what is simulated (say this on stage)
| Part | Status |
|---|---|
| Voice | Real: Gemini Live native audio (Vertex AI), always-on conversation, barge-in, tool calls |
| Agents | Real: planner, policy (SOP-7 claim limit), approval gate, executor, verifier; ADK + A2A agent card |
| Browser automation | Real: Playwright drives the apps; Gemini computer use (`gemini-3.5-flash`) takes over when a screen changes; learned steps are replayed |
| State and audit | Real: Firestore (asia-south1), every step audited |
| ERP | Demo legacy-style web app (the agents only use its web UI, never an API) |
| Gmail, Sheets, WhatsApp | Mock web apps / message mock in the prototype |
| Manager approval | `/manager` page with PIN; Gemini Enterprise registration pending (see gemini-enterprise.md) |

Scope: Bolo automates the paperwork after goods arrive (receipt, claim email, shortage log, approval). It does not count cartons, negotiate with suppliers or collect refunds, and it targets web-based ERPs.

## Measured on the deployed service (Cloud Run asia-south1, 30 Nov 2026)
| Metric | Result |
|---|---|
| Hero task (correction → confirm → approval → email → Sheets), API-driven | 3/3 done; 2.6–2.9 s end to end when warm (10.8 s on the first run while Chromium starts) |
| Changed ERP screen with a learned skill (loaded from Firestore) | done; receipt step 3.0 s, task 4.3 s |
| Voice hero scenario, 10 dB SNR dock noise, real-time audio over WebSocket | PASS; voice latency p50 2.8 s, p95 3.9 s; both interruptions stopped Bolo; outcome spoken after approval |

## Measured locally (30 Nov 2026, against Vertex AI)
| Metric | Result |
|---|---|
| Hero task, recorded skills path (5 steps, ERP → Gmail → Sheets) | 3/3 runs completed; 1.4–7.6 s of agent time |
| Changed ERP screen (`?ui=v2`), first time, Gemini computer use | completed in 8–10 model actions, about 60–90 s for the receipt step; skill saved |
| Same changed screen, next time (learned skill replay) | receipt step 3.5–4 s, no model calls |
| Voice latency, end of speech → first reply audio (turns with a tool call) | p50 about 3.0 s, p95 about 3.3 s (includes 0.5 s end-of-speech wait); session quota drops add 8–20 s while reconnecting |
| Noise | Hero, clarification and Tanglish scenarios passed at 10 dB SNR synthetic dock noise (see eval/voice_report.md; re-run after quota increase) |
| Spoken correction | "ruko, 25 nahi 28" changes only the received count; plan version 2; read-back updated |
| Exception handling | claim > ₹10,000 waits for manager; ambiguous supplier asks "Sharma Traders ya Sharma Textiles?"; a failed step stops the task and notifies worker and manager |
| Tests | 36 automated tests passing |

Honest framing for the video: two clocks. Voice responds in about 3 s and narrates; the task itself takes seconds (recorded or learned skills) to about a minute (first time on a changed screen). Never claim the whole task is sub-second.

## Unit economics (fill in from billing after the deployed runs)
Manual baseline: ₹15,000/month operator, about 25 tasks/day → about ₹23 per task. Bolo variable cost per task = Live audio minutes + model calls (policy/verifier mostly off the hot path, computer use only on changed screens) + Cloud Run seconds. Take the real figure from the billing report for the demo runs; do not quote a number before measuring it.

## Links to fill in
- Deployed app: https://bolo-798642284156.asia-south1.run.app/demo (judge view: `/judge`, manager: `/manager`, A2A card: `/.well-known/agent-card.json`)
- Code: `<GitHub repo URL>`
- Demo video: `<YouTube/Drive link>`
