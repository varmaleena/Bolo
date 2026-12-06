# Bolo — competition submission evidence

Current implementation: one application origin, native Gemini Live on Vertex AI, document extraction, driver gate entry, supervisor receiving, version-bound manager approval, browser-driven ERP receipt and POD acknowledgment.

## Target and business impact

Drivers and receiving supervisors at Indian warehouse docks report deliveries by voice in their preferred language. Bolo uses the uploaded invoice/challan and lorry receipt as source evidence, asks for actual counts and condition, and creates authorized records. It does not infer received quantity from a damage photo or treat a source invoice as proof of receipt.

## Judge access

Use the public demo from the homepage. The fictional team is Ramesh (Driver), Suresh (Supervisor), Priya (Manager), in Bolo Demo Logistics. Identity and reporting relationships are predefined; business transactions are not. Each visitor receives an empty isolated workspace. No OTP is needed in the demo; customer organizations retain verified authentication.

Demo sequence: upload invoice/LR → driver gate entry → supervisor received/damaged counts and seal → spoken correction → explicit read-back confirmation → manager approval if policy requires it → verified ERP receipt → driver POD acknowledgment. Show Company ERP from the same sidebar, and Manager → Deliveries → Automation details for the agent's actions and measured results.

## Evidence and limits

| Criterion | Current evidence | Required before claiming full completion |
| --- | --- | --- |
| Use case and impact | Concrete receiving, exception approval and claim/POD paperwork | Observe paired manual and assisted labor trials; use `eval/impact_report.py` with actual costs |
| Gemini capability | Native Gemini Live, actual multimodal source extraction, tool calling, approval gates, browser execution and verification | Capture current multilingual interruption/correction run; Gemini Enterprise publication remains blocked/unverified |
| Product quality | Isolated roles, authenticated customer teams, version checks, same-origin ERP, durable snapshot implementation | Real-bucket restore acceptance, release configuration, backup/retention and field trials |
| Innovation and presentation | Voice-to-transaction with source evidence, human decisions and visible verified system changes | Show one continuous current workflow; distinguish transaction completion, external delivery and draft preparation |
| Acoustic resilience | Native-audio synthetic-noise regression exists; human-recording replay harness added | Recorded representative speakers and actual warehouse noise; no field accuracy or sub-second guarantee |

Automation details (Manager → Deliveries) reports actual transaction counts, verified ERP posts and server-measured response samples. Server response time excludes device playback and network delivery. Workflow elapsed time includes approvals and is not labor saved. ROI stays unmeasured until observed paired trials and attributed costs exist.

Historical reports under `eval/` and older video scripts describe earlier revisions and synthetic trials. They are not proof of the current deployment. In particular, the structured policy test report is not an audio/noise benchmark. Keep failures visible.

See [current readiness](single-origin-readiness.md), [judge instructions](judge-access.md), and [competition acceptance](competition-acceptance.md). No new cloud release was performed by this work.
