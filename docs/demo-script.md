# Demo video script (1:50–2:00)

Setup: laptop with headphones (prevents Bolo hearing itself), Chrome full screen on `https://bolo-798642284156.asia-south1.run.app/demo` at 1920×1080, OBS recording the screen, phone or second speaker playing warehouse noise quietly. Open `https://bolo-798642284156.asia-south1.run.app/manager` once beforehand and sign in with the manager PIN in that browser (the right-hand phone uses the same session). Do one warm-up run, then reset: reload `/demo`.

| Time | Screen | You say / do | Proves |
|---|---|---|---|
| 0:00–0:10 | Title card: "50 crore workers. English-only software." then the legacy ERP form | Voiceover: "Ramesh speaks Hinglish. His ERP speaks English. Ten minutes and 40 clicks per delivery." | Real problem |
| 0:10–0:20 | `/demo`; tap the mic on the worker phone | Bolo greets Ramesh by voice | Live voice |
| 0:20–0:35 | Upload the challan photo, then speak | "Sharma Traders ka maal aaya hai, pachees carton, teen damaged hain" | Vision + Hinglish + noise |
| 0:35–0:45 | Bolo starts the read-back; interrupt it | "Ruko, pachees nahi, atthaees carton" — Bolo stops, "Cartons → 28" flashes, Bolo reads back 28 / ₹12,600 | Barge-in + correction |
| 0:45–0:50 | | "Haan, theek hai" | Spoken confirmation, nothing written before it |
| 0:50–1:10 | Centre: ERP receipt, photo, Gmail draft appear with step timings; red "Human approval required" banner | Bolo: "Receipt ban gaya, Priya ko approval bheja" | Multi-app execution, policy SOP-7 |
| 1:10–1:25 | Right phone: approval card → Approve | | Human in the loop |
| 1:25–1:35 | Email sent, Sheets row, Bolo: "Ho gaya, Priya ne approve kiya" | | End to end |
| 1:35–1:50 | Reload with `/demo?ui=v2` beforehand recorded clip: field renamed, Gemini computer use cursor fills it, "learned skill" next run | Voiceover: "When the screen changes, Gemini works it out once and Bolo remembers." | Self-healing, Gemini computer use |
| 1:50–2:00 | Numbers card from docs/submission.md | "Built on Gemini Live, Gemini computer use, ADK, Vertex AI, Firestore, Cloud Run." | Business value |

Backup clips to record separately: the interruption, the approval, the `?ui=v2` recovery, and the ambiguous supplier ("Sharma ka maal aaya hai…" → "Sharma Traders ya Sharma Textiles?").

Do not load-test or run the eval within an hour of recording (Live quota).
