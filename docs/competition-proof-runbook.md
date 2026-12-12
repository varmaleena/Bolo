# Competition evidence and recording runbook

Use the same driver, supervisor, manager and ERP story in `demo-pitch-script.md`. The new evidence appears in **Manager > Scorecard & Analytics > Measured demo results**. It is intentionally outside the worker's main flow.

## What the measurements mean

- **Server voice response:** server energy VAD to first model audio. Excludes device playback and the network to the device.
- **Device response:** browser energy VAD to scheduled audio start. Includes network delivery and audio queue delay. It is a client-reported estimate, not a speaker/microphone hardware loopback measurement. Typed turns are excluded.
- **First spoken delivery report to device notification:** first audio-originated receiving report that calls the submit tool through the verified ERP notification on that same phone. Includes clarification, correction and approval waits. It starts with the supervisor report, not driver arrival or physical unloading. Typed starts, refreshes and intervals without a voice-start marker stay unmeasured.
- **Spoken confirmation to device notification:** final spoken consent to receipt of the verified ERP event on the same worker device. It includes model/tool time, manager wait, the browser operation and return-network delivery. Keep that phone's tab open until the ERP finishes. Refreshing discards that in-memory interval rather than inventing a replacement. This starts at final confirmation, not the beginning of the whole unloading conversation.
- **Server confirmation to verified ERP:** persisted worker consent to the ERP verifier's completed result. Approval wait is shown separately. Processing plus queue is the residual. Negative or missing intervals remain unmeasured.
- **Browser + verifier:** elapsed execution inside the ERP browser driver. The table shows the actual `skill`, `computer_use` or `learned_skill` path, verifier verdict, cross-check and model when available.

The system never labels an unverified receipt as end-to-end verified success. Evidence is tenant/team scoped. Repeated client submissions are idempotent and cannot replace a measurement with different values. Existing deliveries without new timestamps stay unmeasured.

## Demonstrate a layout change

1. Start a fresh isolated demo and select the alternate ERP layout in the manager evidence panel before confirming the next receiving task.
2. Complete a delivery, including any necessary manager approval. Follow the ERP browser in Automation details.
3. Inspect the saved receipt and timing table. If the standard skill does not match the alternate labels, computer use handles the form and the verifier checks the result.
4. Complete another delivery on that layout to show a learned-skill replay. Only verifier-approved candidates become replayable skills. Skills are scoped to the organization and ERP connection.
5. Do not delete receipts or disable verification to force a success. If recovery fails, record that attempt. An existing learned skill can handle a layout directly, so the path shown in the actual run is authoritative.

The layout experiment endpoint is restricted to managers in an isolated demo. It cannot change a customer's ERP URL or layout settings. An offline browser regression exercises the real browser and verifier but uses a deterministic fallback. Label it accordingly; it does not prove live model recovery.

## Capture human voice and noise

Open **Capture evaluation audio locally**. Record a consented utterance or background sample. Stop to download an uncompressed mono 16-bit, 16-kHz WAV. The raw recorder disables enhancement to retain the original noise conditions. It does not upload recordings or create business records. Live Bolo continues to use its own microphone processing.

Copy `eval/field/manifest.example.json` to `artifacts/field/manifest.json`. Place your recordings in `artifacts/field/recordings/` and a separate recorded noise WAV alongside the manifest. The manifest's cues are evaluation inputs, not seeded business records. Record the correction as two turns and retain ambiguous/failed cases. All manifest recordings are validated before the harness opens a sandbox or calls Gemini.

```powershell
python eval/field_voice.py artifacts/field/manifest.json --output artifacts/field/quiet.json
python eval/field_voice.py artifacts/field/manifest.json --noise artifacts/field/noise.wav --snr-db 10 --output artifacts/field/noisy-10db.json
```

These commands call the real voice model with your supplied recordings in an isolated sandbox. Review speech transcriptions, quantities, language, clarifications and tool actions. Automated checks include expected tools, forbidden confirmations, clarification results and server voice timing. A passing lab replay is not warehouse certification. Record the physical microphone, noise source/distance and test conditions for the video. Keep raw recordings and private transcripts under ignored `artifacts/`.

## Measure cost and manual work

Record each real attempt in the observation form, including failures. Select language/environment and record completion, quantity accuracy, clarification requests and active handling time. Use a unique pair ID for one manual/Bolo comparison with the same scenario, language and environment. Unknown costs stay blank. Include review and retry work in handling time. Specify in notes whether a cost includes labor or only processing.

The comparison reports matched successful quantity-correct pairs and separately counts all attempts. This avoids quietly excluding failures from the success rate. Model-token cost in the existing counter is an attributed model estimate, not total cloud cost or total cost of service. No manual INR 20–25 baseline is preloaded.

Download observations CSV to run the existing paired impact report:

```powershell
python eval/impact_report.py artifacts/field/bolo-observed-trials.csv --hourly-labor-inr <observed-rate> --output artifacts/field/impact.json
```

Use measured labor rates. If costs in the CSV already include labor, do not add the same labor cost a second time. No INR conversion, ROI extrapolation or field-accuracy percentage appears without corresponding observations.

## Claims to keep accurate

Approvals happen in Bolo. Gemini Enterprise publication remains unverified. ADK code exists, but the receiving path's trace must establish which agents actually ran. Keep the main continuous story, show the new evidence segment and label sped-up browser footage. Do not claim a response is sub-second or a transaction costs a few rupees unless that run's measurements support it.
