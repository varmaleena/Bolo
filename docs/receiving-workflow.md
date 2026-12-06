# Receiving from gate entry to closure

The public demo and authenticated application use the same receiving components and validation. Demo identities are fictional; uploaded documents and user-confirmed transactions supply business facts. Customer sessions remain verified and role-scoped.

## Driver and supervisor

The driver uploads the source invoice/challan and LR, and confirms gate entry. The supervisor reuses that document and arrival instead of uploading it again. Bolo collects actual quantities and condition by voice, asks for missing facts, reads back the proposed transaction and waits for confirmation. Policy exceptions require a current-version manager decision.

For the supplied 30-carton example, a report of 28 received and 3 damaged means 2 short. It does not mean 25 received. Accepted, inspection-held and rejected quantities must sum to the 28 physically received. Shortage is never stock.

## After manager approval

Approval opens **Manager → Deliveries**, focused on that delivery. The record connects the original source, receiving facts, approval, ERP result, stock disposition, claims, POD and history. Execution and ERP copying happen independently; an approved transaction can still have an unverified ERP receipt.

The manager confirms accepted, held and rejected quantities with an inspection reason. Undamaged quantity alone is not available inventory. The internal ERP records and verifies the disposition, with monotonically versioned updates to reject stale requests. A failed synchronization stays visible and retryable. A third-party ERP without a disposition adapter cannot report a successful stock update or satisfy closure.

The driver accepts or disputes the POD. A dispute prevents gate-out. The manager can record corrected remarks and request acknowledgment again, or explicitly authorize release with an exception. Manager release is never represented as the driver's signature. Prior acknowledgments remain in versioned history.

Driver departure does not wait for later claim recovery or internal inspection holds. Acknowledgment or an authorized release can complete the trip while the delivery case remains open for back-office follow-up. This avoids keeping a truck at the dock until a supplier pays a claim.

## Documents

GRN, POD, discrepancy report and commercial claim documents follow the supplied boxed A4 structure: issuing/receiving parties, source references, item table, quantity/value summary, LR/vehicle/seal/e-way references, remarks and acknowledgment area. One-line source examples fit on one A4 page; longer real documents paginate.

Documents are generated from stored facts, not seeded templates with invented parties, rates or counts. Unknown fields say Not provided. Proposed claim values are identified as proposed. The original supplier invoice is retained and never reissued as a new receiving invoice. Electronic acknowledgment is shown as an audit record; no handwritten signature is fabricated.

Each material case change creates a receiving-document revision. The timeline links earlier GRNs; revision-qualified document URLs preserve prior receiving snapshots. The downloadable ZIP includes receiving PDFs, the original uploaded file when available, and any issued service invoices/credit notes as of download. Its manifest distinguishes the receiving revision from independently issued billing documents.

## Claim and recovery tracking

Damage and shortage claims begin unassigned. A manager explicitly approves responsibility, party, amount and supporting explanation; the original policy calculation is not treated as a liability decision. Recoveries track reviewed, queued/submitted, acknowledged, partially settled, settled and waived states. External message or payment references are required for manual follow-up. Settlement cannot exceed the remaining approved claim.

Configured customer organizations can send a reviewed claim by email through the durable notification outbox. Provider acceptance means submitted, not acknowledged or paid. Uncertain dispatch is not blindly retried. Public demo sending is disabled; downloads and explicitly recorded follow-up remain available. No external messages are sent by the acceptance scripts.

## Optional service billing

Unloading or handling services can be invoiced only from explicit customer, service-charge and issuer information. Supplier goods values and damage claims are not copied into service charges. Customer organizations require an administrator to configure the issuing business. A demo manager can configure only their isolated sandbox billing profile; its invoices are marked as sandbox documents. Draft, issue, cancellation and full-credit-note actions retain the existing immutable invoice lifecycle.

## Closure

Closing requires completed receiving, a verified ERP receipt, confirmed/synchronized stock, no stock hold, completed driver acknowledgment or an explicit manager resolution, and resolved or waived recovery claims. Operational completion and recovery resolution remain separate. Issued service invoices have their own lifecycle and do not establish that a customer paid.

The separate Live workspace navigation item was removed. Browser screenshots, agent steps and response diagnostics are optional under **Automation details** within Deliveries. The ERP is available through the same Bolo origin.

## Verification

`scripts/check_receiving_e2e.py --source <path> --received 28 --damaged 3` creates a separate empty demo, uses actual Gemini extraction and browser ERP posting, checks disposition synchronization, downloads documents, resolves a driver dispute, acknowledges again and closes after explicit recovery waivers. It does not send messages or fabricate payments. Artifacts and private browser state stay in ignored `artifacts/receiving-e2e/`.

Tests also exercise partial settlements, dispatch idempotency, cross-tenant rejection, driver-only POD access, stale document revisions, admin billing permissions and stale ERP stock writes. Actual provider delivery still requires organization credentials. Cloud durability, field acoustics and Gemini Enterprise publication retain the separate acceptance requirements in `docs/competition-acceptance.md`.
