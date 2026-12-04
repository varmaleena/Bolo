# Before demo day: Live quota and Gemini Enterprise

## 1. Raise the Gemini Live quota (do this first; approval can take days)
Repeated tests hit "1011 Resource exhausted" on `gemini-live-2.5-flash-native-audio` (us-central1). Bolo reconnects and fails over to us-east4, but a drop costs 8–20 s on camera.

1. Google Cloud console → project `work-511514` → IAM & Admin → Quotas & system limits.
2. Filter: service "Vertex AI API", text "live" or the model name. Look for concurrent Live API sessions and requests per minute for the native-audio model in `us-central1` (and `us-east4`).
3. Select each, Edit quota, request a higher value (for example 10 concurrent sessions), and give the reason "hackathon demo, real-time voice agent".
4. If the model shows as shared capacity (no editable quota), the fallback region and a quiet recording time are the mitigation; record early in the day.

## 2. Register Bolo in Gemini Enterprise (25% criterion)
Needs a Gemini Enterprise subscription or trial in the project.

1. Console → Gemini Enterprise (AI Applications) → create or open an app.
2. Agents → Add agent → "Custom agent via A2A" (or "Agent Development Kit" if offered).
3. Agent card URL: `https://bolo-798642284156.asia-south1.run.app/.well-known/agent-card.json`. A2A endpoint: `https://bolo-798642284156.asia-south1.run.app/a2a`.
4. Test in Gemini Enterprise chat: "Show every claim Bolo filed today above ₹10,000" and "Which supplier has the highest damage rate this week?"
5. Record this as a 10–15 s backup clip for the video.

If you can't get Gemini Enterprise access in time, show the A2A agent card and the `/manager` approval in the video and say Enterprise registration is the next step. SPEC section 13 allows that fallback.
