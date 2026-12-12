# Competition acceptance and release evidence

This is the current acceptance path. Older demo scripts and reports are historical. Keep generated transcripts and observation files under ignored `artifacts/`; obtain consent before recording people.

## Product demonstration

Open the homepage → public demo. Ramesh is the fictional Driver, Suresh the Supervisor, and Priya their Manager. Profiles are predefined; receipts, counts, approvals and ERP outcomes are created from uploads and explicit actions. Refresh preserves the current sandbox. Start fresh creates a different empty sandbox. Customer authentication is unaffected.

Tap Start voice once to unlock microphone/audio. Upload an invoice/challan with an LR. Show driver gate entry, supervisor counts/condition, one spoken correction, explicit read-back confirmation, approval-required exception, a verified Company ERP receipt and driver POD acknowledgment. Use two languages or a code-switched turn. Show Measured demo results under Manager → Scorecard & Analytics. Do not claim external email/WhatsApp delivery unless its provider confirms it.

## Acoustic acceptance

`eval/enterprise_voice_smoke.py` exercises the real native model with synthesized speech and deterministic 15 dB noise. It inspects tool arguments without executing them. Its result is a bounded synthetic regression, not human accent or noisy-dock certification. Preserve failed runs and compare after a fix.

For consented human recordings, prepare uncompressed mono 16-bit 16-kHz WAV files. A field manifest has this structure (file names refer to your own recordings):

```json
{"cases":[{"id":"telugu-receiving","language":"తెలుగు","turns":[{"wav":"receiving.wav"}],"expected_tools":[{"name":"submit_task","args":{"cartons_received":20,"cartons_damaged":3}}]}]}
```

Run against an isolated public demo, never a customer organization:

```powershell
python eval/field_voice.py artifacts/field/manifest.json --noise artifacts/field/warehouse.wav --snr-db 10 --output artifacts/field/result-10db.json
```

Repeat clean and at 15/10/5 dB with the same recordings, then hold out additional speakers. Include Hindi, Telugu, Tamil, English, Hinglish and actual Tamil-English code-switching. Review numbers, source grounding, preferred language, clarification and spoken read-back. Test interruption and echo behavior manually on the actual phone/browser; the replay harness does not certify them. Read-back/confirmation must precede mutation. An unclear or failed case must remain a failure, with no fabricated business result.

## Measured business impact

The tenant-scoped evidence endpoint reports only authorized team transactions, verified ERP posts and persisted server response samples. Server energy-VAD timing excludes device playback and network delivery; it is not a guaranteed perceptual response time. Text turns are excluded from voice samples. Up to 200 recent turns are retained per measured session.

Record paired manual/Bolo trials in the header-only `eval/impact-observations.csv` format. Use the same pair ID, language and environment; include human review/retries in active labor seconds and include failed attempts. Supply attributable model, compute, storage and other costs. Empty costs remain unknown.

```powershell
python eval/impact_report.py artifacts/observations.csv --hourly-labor-inr 150 --output artifacts/impact.json
```

The labor rate in that command is an example input, not a measured Bolo assumption. The report shows success counts separately and only computes savings for comparable successful pairs. No ROI claim exists until representative observations and cost attribution are available. Local structured-policy fixture times are never voice benchmarks.

## Durable ERP and cloud release

Set `ERP_GCS_BUCKET` to a private bucket. `infra/runtime_config.py` defaults it to the configured private media bucket. Snapshots use a separate `erp-snapshots/` prefix and hashed organization paths. Generation-pinned reads and conditional writes protect against stale writers. Storage failure prevents successful completion; the executor must verify/reconcile before retrying an uncertain submit. Local mode remains file-backed. This reference ERP is intended for one active instance; snapshot protection does not make in-process job/event fan-out horizontally scalable.

Before release, test real-bucket upload → process/container replacement → receipt restore, cross-tenant absence, denied bucket permission and competing revisions. Enable and verify bucket versioning/restore and retention appropriate to the organization. Do not auto-delete customer records. Anonymous workspace expiry blocks access but is not yet a complete retention cleanup service.

Read current cloud configuration without changing resources:

```powershell
python scripts/cloud_preflight.py --project work-511514 --region asia-south1 --service bolo --output artifacts/cloud-preflight/release.json
```

Current read-only inspection found missing Firebase web configuration, private media/ERP buckets and missing explicit secure-cookie/fixture-disable/internal-ERP flags in the older deployed revision. Fix configuration and verify service-account access before releasing the current container. No new deployment is implied by a successful local build.

Gemini Enterprise discovery returned HTTP 403. Obtain app access and implement the authorized read-only text companion bridge before registering. Native Live transport is not supported by the Gemini app; it remains in Bolo. See [Enterprise readiness](gemini-enterprise.md). Do not weaken customer authentication to get a demo registration working.

## Verification in this change

- Full backend regression: 142 passed. The suite emits dependency deprecation and Windows subprocess cleanup warnings; these are not a production load test.
- Frontend tests and production build passed, including localized dock controls and error feedback.
- ERP snapshot tests passed generation conflict, restart/restore semantics, organization isolation and outage handling using an isolated storage double; real Cloud Storage restore remains an acceptance item.
- Native synthetic 15 dB regression initially failed an English document question that unexpectedly requested a business tool. The prompt was corrected, the failure report preserved, and the subsequent five-language run passed all five cases. This is not proof of all accents or production acoustics.
- Actual local browser check passed no-OTP roles, same-origin empty ERP, framed phone/dark sidebar, and native Telugu greeting with Ramesh's demo identity.
- Cloud preflight and Gemini app discovery were read-only. The older cloud service was not replaced.

## Current instrumentation

See [the evidence runbook](competition-proof-runbook.md) for device playback timing, voice-confirmation-to-ERP traces, approval wait, the isolated alternate layout, local WAV capture and paired observation recording. These additions make evidence collectable; they do not replace a real noisy-floor trial.
