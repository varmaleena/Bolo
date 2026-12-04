# LinkedIn posts (10% of the score: post during the build, not only at the end)

Tag on every post: Google Cloud, YourStory, Hack2skill · Hashtag: #BuildwithGemini

## Post 1 — now (build in public)
India's warehouses run on English-only software, but the people receiving trucks think and speak in Hinglish, Tamil and Telugu.

For #BuildwithGemini we're building Bolo: a supervisor just talks — "Sharma Traders ka maal aaya hai, 28 carton, 3 damaged" — and Bolo enters the goods receipt in the ERP, drafts the damage claim, logs the shortage and asks the manager to approve. No API integration, no typing.

Under the hood: Gemini Live for real-time voice, Gemini computer use to operate the existing web apps, ADK agents for planning and policy, Firestore and Cloud Run.

Team AgentForge. More soon.

## Post 2 — mid-build (attach a 10–15 s screen clip of the interruption)
The moment we're proudest of: interrupting the AI.

Bolo starts reading back "25 carton…", the supervisor cuts in "ruko, 25 nahi 28", Bolo stops mid-sentence, changes only that one field, and reads back the new claim amount. Nothing is written to any system until the worker says "haan".

#BuildwithGemini

## Post 3 — the self-healing clip (attach the ?ui=v2 clip)
What happens when someone renames a field in the ERP? Classic bots break.

Bolo's recorded step fails, Gemini computer use looks at the screen and finishes the form, and Bolo saves what it learned. Next time the same screen takes 4 seconds instead of a minute, with no model calls.

#BuildwithGemini

## Post 4 — after submission (attach the 2-minute demo)
Here's Bolo end to end: voice in Hinglish with dock noise, a spoken correction, three apps operated, a manager approval, and "Ho gaya" — in about a minute and a half.

Thanks Google Cloud, YourStory and Hack2skill for #BuildwithGemini.
