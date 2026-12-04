# Bolo: final 2-minute video script

Technical demo, no people on screen and no advertising. The video mixes three kinds of footage:
- **AI clips** (Google Flow / Veo): establishing shots of the dock and the paperwork problem. They show no people.
- **Real screen recording**: the actual app, live Gemini voice and the real browser entering data into the ERP.
- **Plain cards**: the architecture and the measured numbers.

Total running time is 2:00. Export at 1920×1080, 30 fps.

---

## Timeline

| # | Time | Source | Picture | Voiceover |
|---|---|---|---|---|
| 1 | 0:00–0:08 | AI clip A | Night loading dock, a closed lorry backed in, a numbered seal on the door latch | "Every day, lakhs of lorries unload at Indian warehouses. The paperwork still happens on paper, in English, after the work is done." |
| 2 | 0:08–0:16 | AI clip B | Clipboard with a lorry receipt, handwritten remarks, carbon copy; one dented carton in a stack | "Shortages and damage get written on the driver's copy, then retyped into the ERP hours later. Claims are missed; the driver waits." |
| 3 | 0:16–0:28 | Card | Architecture, built up in 3 steps (see below) | "Bolo is a voice agent on Gemini Live. It talks to the driver and the supervisor in their language, follows the real receiving process, and operates the company's existing ERP through its screens, with no API integration." |
| 4 | 0:28–1:24 | **REAL recording** | The example run below, edited to 56 s | Mostly the live audio. Short labels on screen (listed in the run) |
| 5 | 1:24–1:38 | **REAL recording**, take 2 | The ERP screen has changed: the recorded step fails, Gemini computer use completes it, and the next receipt replays the learned skill | "When the ERP screen changes, the recorded step fails. Gemini computer use reads the screen and finishes the form. Bolo keeps that as a learned skill and replays it next time without a model call." |
| 6 | 1:38–1:50 | Card + real | Measured numbers card, then 3 s of the audit trail for this delivery | "Every step is audited. Debit notes and claims stay drafts until a person sends them." |
| 7 | 1:50–2:00 | AI clip C, then end card | Gate barrier lifts and the lorry leaves the dock; end card | "Bolo. Speak the delivery; the paperwork follows." |

Voiceover pace: about 2.4 words per second. Use a calm, neutral voice with no music bed under the live audio. Keep any music very quiet in the AI clips only.

---

## AI clip prompts (Google Flow / Veo)

Use the same style lines in every prompt so the clips match. Each clip is 8 seconds. Generate 2–3 variants and pick the steadiest.

**Shared style (append to every prompt):**
> Cinematic documentary realism, 35mm, shallow depth of field, slow steady dolly, natural sodium-vapour and cool LED light, muted teal-and-amber grade, light haze, no people, no faces, no hands, no text overlays, no logos, no brand names, 16:9, 8 seconds.

**Clip A: dock at night (0:00–0:08)**
> A large Indian warehouse loading dock at night. A closed blue-and-yellow goods lorry is reversed against the dock door, its rear doors shut. Slow push-in toward the door latch, where a small numbered plastic security seal hangs from the handle. Stacks of brown corrugated cartons on pallets inside the open dock, a pallet jack parked. Wet concrete reflects the dock lights. Empty scene, no people.

**Clip B: the paper problem (0:08–0:16)**
> Extreme close-up, top-down, of a clipboard on a pallet holding a printed lorry receipt with a carbon copy underneath. Handwritten blue-ink remarks in the margin, numbers crossed out and rewritten. Slow rack focus from the paper to the stack of brown cartons behind it, where one carton has a crushed, torn corner. Overhead warehouse light flickers slightly. No people, no hands, no readable text.

**Clip C: gate out (1:50–1:58)**
> Warehouse exit gate at dawn. A red-and-white boom barrier slowly lifts. A goods lorry pulls forward and drives out of frame onto an empty road. Static wide shot, soft morning mist, sky turning orange. No people, no readable number plates, no text.

*Optional clip for scene 5: the screen has changed (only if you want an AI transition)*
> Abstract macro shot of a computer monitor's pixels as a web form re-arranges itself: fields slide and change shape in soft focus, cool blue light, slow drift. No readable text, no logos, no people.

---

## Architecture card (scene 3), 3 build steps of about 4 s each

1. `Driver phone` and `Supervisor phone` (mic, camera) → `Cloud Run gateway (WebSocket)` → `Gemini Live API (native audio, barge-in, tool calls)`
2. `Bolo workflow`: gate entry → count with seal check → policy and manager approval → atomic goods receipt → debit note to the supplier / claim to the transporter → proof of delivery (POD) to the driver
3. `Playwright browser` → `Company ERP (existing web app)`, with a dashed box `Gemini computer use (when the screen changes)` → `Learned skills`. Underneath: `Firestore: state + audit`.

---

## Example run to record now (scene 4)

### What you're recording
One lorry, start to finish:
1. The **driver** reports the lorry by voice.
2. The **supervisor** counts it: seal intact, 30 on the LR, 28 arrived, 2 damaged.
3. Bolo routes the 2 short to a **supplier debit note** and the 2 damaged to a **transporter claim**.
4. The **manager** approves.
5. Bolo **enters the receipt in the company ERP through a browser** you can see.
6. The **driver** gets the POD and says "theek hai".

### One-time setup (about 2 minutes, not recorded)

The local recording server runs at `http://localhost:8010` with a fresh organization, "Sharma Logistics - Hyderabad Dock 1", and three test sign-ins. The demo ERP runs at `http://127.0.0.1:3001`. If either stops, ask Claude to restart `bolo-recording` and `bolo-erp`.

Everything is on **one page: `http://localhost:8010/demo`** (also linked from the homepage). The left sidebar lists the four screens: **Driver** and **Supervisor** (each shown inside a phone frame), **Live workspace** and **Manager**. Click one to show it, or press **Alt+1 / 2 / 3 / 4**. Every screen keeps running in the background, so live voice and updates continue while you switch. Red badges show lorries waiting at the dock and approvals waiting for the manager.

Sign in once, in one Chrome window: open **`http://localhost:8010/rec-signin`**. It signs in all three test people (this link only exists on the local recording server) and opens `/demo`.

Each sidebar row should show a green dot with the person's name (Suresh · Driver, Ramesh · Warehouse Supervisor, Priya). On the deployed app, don't paste anything: open `/demo` and sign each screen in with its own Firebase test number (see `docs/judge-access.md`).

Press F11 for full screen before you record.

**Microphone rule:** both phones listen even when hidden. Keep only the phone you're speaking to unmuted (tap its mic to turn the other off).

Have `docs/demo-assets/sharma-invoice-lr.png` ready. It's a fictional invoice with an LR section: 30 cartons, vehicle TS09 UB 4521, LR 4521, seal SL-88231. **Always upload it.** It gives Bolo the PO and price, so the ERP entry takes the fast recorded path. Without it, Bolo has to ask for the price, and Gemini computer use can run out of steps.

A browser window opens by itself and types into the company ERP (LegacyERP). That's the real browser Bolo drives. The Live workspace's **Company ERP (browser)** tab shows the same screenshots, so you can record that tab instead.

**For the brief:** the judges must hear at least one interruption or spoken correction, and more than one language. Beats 4b and 9b below cover both. Record with a fan or street noise in the background if you can.

### Shot list and lines

Record the full screen continuously and cut it down to 56 s later. The lines are Hinglish; say them naturally. Bolo answers in Hinglish.

| Beat | Window | You do / say | Bolo does | On-screen label (add in editor) |
|---|---|---|---|---|
| 1 | Driver (Alt+1) | Tap the mic. Upload `sharma-invoice-lr.png` with the upload button. | Reads the invoice and LR with Gemini | "Gemini reads the invoice + LR" |
| 2 | Driver | "Gaadi number TS09 UB 4521, Sharma Traders se maal hai. Bilty number 4521, tees packages, seal number SL 88231, transporter VRL Logistics." | Calls `report_arrival`, repeats the vehicle and LR number, says to wait for unloading. The "Gate entry" card shows At the dock. | "Gate entry by voice" |
| 3 | Driver → Supervisor (Alt+2) | Mute the driver mic. Switch to the supervisor and unmute. | The supervisor phone shows the lorry under **At the dock**. Bolo may announce it. | "Supervisor sees the lorry" |
| 4 | Supervisor | "Sharma Traders ki gaadi khali ho gayi. Attaais carton aaye, do damaged hain." | Asks: "Gaadi ki seal theek hai ya tooti hui?" | "Seal check before counting" |
| 4b | Supervisor | Interrupt Bolo mid-question: "Ruko ruko, attaais nahi, sattaais aaye." (27, not 28) then "Seal theek hai." | Stops talking at once (barge-in), takes the correction, and asks only what is still missing | "Interruption + spoken correction" |
| 5 | Supervisor | (if you skipped 4b) "Seal theek hai." | Reads back: received 28 of 30, 2 damaged, 2 short, seal intact; debit note draft to the supplier for 2 short, ₹8,400; claim draft to the transporter; claim ₹8,400. Confirm? | "Shortage → supplier · Damage → transporter" |
| 6 | Supervisor | "Haan, confirm." | Says it needs manager approval | "Exception goes to the manager" |
| 7 | Manager (Alt+4) | The red badge shows 1 waiting. Open the delivery, look at the reasons (packages differ from the LR, damaged item) and tap **Approve**. | The receipt is committed | "Manager approves" |
| 8 | Live workspace (Alt+3) + the ERP browser window | Watch. | The browser logs in to LegacyERP and fills the goods receipt. A toast reads "Entered in company ERP as GR-…" | "Bolo operates the existing ERP: no API" |
| 9 | Driver (Alt+1) | Unmute the driver mic. | Bolo reads the POD remarks to the driver: received 28 of 30, 2 damaged, 2 short, seal intact. The POD card appears with Accept / Dispute. | "POD back to the driver" |
| 9b | Driver | Speak Telugu (or Tamil): "Sare, ardham ayyindi." ("OK, understood.") | Bolo answers in the same language | "Telugu ↔ Hinglish, same agent" |
| 10 | Driver | "Theek hai, sahi hai." (or tap **Accept · theek hai**) | Signed: accepted. Gate out is recorded, with the time at the dock | "Driver co-signs · gate out" |
| 11 | Driver | Tap **Open POD (PDF)**. | The POD PDF opens with the remarks | (no label, hold 2 s) |

If the live voice drops, press the reconnect button and repeat the line. You only need one clean take of each beat; they're cut together anyway.

### Take 2: the ERP screen has changed (scene 5)

Ask Claude to restart with **`bolo-recording-v2`**. It keeps the same data, but LegacyERP shows a redesigned form with renamed fields.
1. Run one new delivery fast: the driver reports a new vehicle, `TS09 UB 7788`, LR `4533`, 30 packages, seal `SL-88240`. The supervisor says "Tees aaye, sab theek, seal theek hai" and then "haan".
2. In the Live workspace, the company-ERP step shows the recorded step failing and **Gemini computer use** taking over. The popped-up browser shows the cursor moving across the new form. The toast reads "…Gemini computer use completed a changed screen".
3. Run one more delivery (`TS09 UB 7790`, LR `4534`). The toast now says "learned skill, no model calls", and the step is much faster.

Measured on 3 Dec 2026 (local, real Gemini): Gemini computer use completed the changed screen in about 50 s (8 actions); the learned skill replayed the same entry in 3.2 s with no model calls. In the edit, speed up the computer-use part 4–6× and label it "sped up". Show the replay at real speed.

### Numbers for scene 6 (use only what you measured)
From the local rehearsal on 3 Dec 2026:
- ERP entry by browser took 1.6 s of browser work.
- The whole flow from gate entry to gate out took 29 s, with the manager approving immediately.

Replace these with the times from your own recording if they differ. Don't show any number you didn't measure.

---

## End card (1:58–2:00)
**Bolo**: voice agent for warehouse receiving
Gemini Live API · Gemini computer use · Vertex AI · Firestore · Cloud Run
Team AgentForge
