# Workflow audit - 2 December 2026

Scope: role separation, extracting a challan, clarifying actual delivery facts, manager review documents, and approval/retry safety. This is an implementation audit, not a production security certification.

## Fixed

| Problem found | Resulting behavior |
| --- | --- |
| Every successful login opened Worker | Employees open Worker; managers, administrators and owners open Manager. Invitation acceptance follows the assigned access role. |
| Managers had Worker navigation and empty-state buttons | Worker navigation is exclusive to employees. Manager ERP/activity links lead to manager review. Direct manager voice/onboarding WebSockets are denied server-side. |
| Hidden worker/home components remained mounted in other screens | Only the relevant App screen mounts. The live activity feed hydrates authorized stored task state instead of requiring an employee draft in that manager browser. |
| Partial reports lost quantities or treated unknown as zero | Both live and typed paths preserve reported fields. Unknown quantities stay null. Missing details are asked one at a time in the selected language. |
| Questions triggered another fixed missing-field question | Live instructions and text parsing answer from available source/current-task context before asking a relevant follow-up. Unsupported capabilities must not be promised. |
| The uploaded challan was underused | Source supplier, PO, price, currency, quantities and line items remain attached to the task. An explicit “all arrived” confirmation can use the printed quantity; upload alone cannot confirm receipt. |
| No generated manager document | Employee confirmation creates an idempotent delivery reconciliation or damage claim draft. Managers see source details, actual counts, claim amount, original attachment and downloadable PDF. |
| Repeated tool calls created new previews | A request fingerprint scoped to tenant and live session reuses an unchanged pending preview. Existing non-pending reports cannot be replayed as new work with that fingerprint. |
| Quantity or price discrepancies could bypass review | Differences from the source quantity, claim price or supplier require manager review. Damage claims use actual confirmed quantities and decimal rounding. Shortages are shown separately, not silently added to a damage charge. |
| Rejected/cancelled/undone tasks could be reconfirmed | These states now reject confirmation/execution. |
| A stale approval object could override a previous decision | The pending-to-decided update is conditional and atomic in SQLite and native Firestore. A second decision returns conflict. |
| Corrections could change document ownership or lose source context | Corrections retain the original owner, creation time and source. Price and currency are correctable, fractional carton corrections are rejected, and superseded review documents/approvals are invalidated. |
| Report rendering had no production dependency/font support | ReportLab and HarfBuzz are pinned. The container installs Noto fonts; the PDF renderer supports native-script text and repeating, splittable item tables. |
| User-facing labels implied disconnected integrations | The live claim step is labelled as a claim draft rather than a sent Gmail action. Delivery documents explicitly remain not sent. |


## Hardening completed after the deeper audit

- Original WebSocket identity is bound to its organization, role and session context. Logout, suspension and organization switches invalidate connections. Firebase disabled/deleted/revoked accounts are checked through the administrative API with a maximum 30-second cache. Older sessions require sign-in once.
- Evidence references require an authorized uploaded-document record, including during PDF generation. Images use permanent authenticated application URLs, private GCS retrieval and SHA-256 verification. Configured cloud storage failures fail the upload rather than silently storing an ephemeral local copy.
- Confirmation and approvals bind to the exact plan version and amount. Corrections invalidate prior approvals and documents. Receipt, claim, ledger, steps, completion state and audit commit in one SQLite or native Firestore transaction.
- Persisted execution jobs use leases, bounded retries and recovery after process restart. Undo fences execution and atomically voids committed records. Synchronous execution database calls run outside the audio event loop.
- Claims allocate damage per source product and price. Aggregate damage cannot be guessed across multiple items. Inventory receipts separate product, unit and location. Currency changes cannot relabel a source price; explicit local prices with a currency discrepancy require manager review. Booleans, fractional counts and unbounded amounts are rejected.
- New Entry rotates the client session, tombstones the old entry and blocks late submissions/uploads. Remembered personal devices use persistent drafts; shared devices use tab storage. Logout/account changes clear private drafts. Employee Manager View action removed.
- Model routes have distributed request budgets, concurrent live-session limits, PCM budgets, transport message limits, multipart byte limits and image processing concurrency bounds.
- Deployment validates Firebase and private GCS configuration before provisioning, supplies runtime settings, and grants the service account Firebase account-read and bucket-scoped media permissions. No cloud rollout or IAM mutation was performed as part of this local fix.

## Document semantics

A supplier challan or invoice remains the original source. Bolo does not silently turn it into a newly issued tax invoice. After the employee confirms actual received and damaged counts, it generates the appropriate manager review document. Damage claim drafts show unit value, actual damaged quantity, claim total, original source totals, shortages, and evidence when locally available. Manager approval continues to gate exceptional transactions. Ordinary policy-approved receipts also have a document in the manager document list.

No fixtures or demonstration transactions are added to the application database by these changes. Automated tests use isolated stores; layout QA artifacts are under ignored `artifacts/document-qa/`.

## Follow-up completion

- Source replacement and evidence updates now invalidate the corresponding preview/approval atomically. Old confirmation cannot execute a replaced document.
- Native PDF intake is implemented with a 12 MB / 20-page limit. Real Gemini extraction was exercised against the existing challan. Numeric model monetary responses are normalized without accepting booleans or non-finite numbers.
- Persisted notification inbox, 10-minute reminders, 30-minute escalation, and bounded delivery retries survive service restarts. Workers can read and acknowledge notices by voice. Ambiguous email/WhatsApp outcomes require explicit reconciliation rather than duplicate automatic sends.
- Organization-configured SMTP, Google Sheets and WhatsApp adapters send actual documents when real accounts are configured. Signed WhatsApp receipts distinguish provider acceptance from delivered/read. No external accounts were fabricated or customer messages sent during testing.
- Business settings, customer charge entry, invoice drafts, atomic numbering/issuance and full credit notes are implemented. Concurrent undo and issuance are fenced. These documents remain separate from supplier challans and damage claims.
- Assigned roles collect additional measured/operational facts and retain them in manager reports and ERP records. Outbound dispatch and quarantined returns do not inflate inbound totals.

## External rollout gates

- Configure actual mail/WhatsApp credentials, approved WhatsApp templates, a service-account-shared spreadsheet and business billing identity. See [setup](delivery-and-billing-setup.md).
- Verify deployed IAM, private media storage, real-recipient delivery and service restarts in the intended cloud project. This change does not silently deploy or grant cloud permissions.
- Run realistic concurrent-user and human-accent/field-noise testing. Native synthetic-audio checks are bounded regressions, not a guarantee of all languages and environments.
- Jurisdiction-specific tax filing/e-invoicing, sensor integration and external accounting reconciliation remain separate integrations. The application does not claim to perform them.


## Verification for this completion

- Full backend suite: 110 passed; frontend suite: 7 passed; production frontend build passed.
- Real Gemini PDF extraction: valid challan, 20 cartons, one item line, using the configured flash model. No application records were created by the model check.
- Native Gemini Live cases: English, Hinglish, Hindi, Telugu and Tamil each passed document-language and 20 received / 3 damaged tool-argument checks with synthetic speech plus 15 dB deterministic noise. Tool calls were inspected, never executed. This is not a real-person accent or browser-permission evaluation. Report: artifacts/enterprise-voice-evaluation.json.
- Customer invoice PDF rendered and visually inspected; layout artifacts stay outside application data.

## Follow-up corrections - 3 December 2026

- Sheets billing events now use the invoice/credit-note total and currency, with explicit document kind, number and original-invoice reference. An existing billing row is reconciled by its stable notification ID instead of appended again. Managers can explicitly reconcile a recorded billing export.
- Issued billing documents retain their notification lifecycle after operational undo. The worker recovers credit-note notices cancelled before their first attempt by the earlier bug; ambiguous or previously accepted sends are not automatically replayed.
- Inbox results prioritize unread notices and expose paging plus full unread/total counts, so a large read history cannot hide older unread messages.
- Managers have an authorized review-context endpoint and a responsive review card with source, evidence, actual quantities, item calculations, all policy reasons and an explicit decision. Rejecting requires a written explanation in the UI.
- Private PDF first-page previews are rendered with Poppler and cached by source hash. Preview access uses the same tenant/team guard as the original upload. The full PDF remains available separately; the preview does not depend on a browser PDF plugin. Container dependencies include poppler-utils.
- Worker guidance follows upload/details/confirmation/processing/manager-review/completed/error/cancelled states. Voice feedback distinguishes listening, thinking, speaking and paused. Unsent typed input is retained during reconnecting, and denied microphone permission has localized recovery guidance.
- The employee phone frame remains a desktop demonstration. On actual small screens the worker UI fills the viewport without simulated device hardware, and follows visual-viewport changes for the keyboard. Manager review uses a wide desktop layout and stacks on mobile.
- Frontend labels for worker guidance and manager approval controls cover all five locales. Business documents, supplier names and recorded source content are preserved as supplied rather than relabelled as translated data.

Verification: 113 backend tests and 13 frontend tests pass. Browser checks use isolated network fixtures and include returning users, native-language controls, denied microphone access, mobile layouts, document/evidence review, approve/reject actions, and voice reconnect draft preservation. No fixture records are added to the running application database.
