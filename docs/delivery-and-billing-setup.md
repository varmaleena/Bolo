# Delivery, billing and role workflows

The local application does not invent business identities, mail accounts, spreadsheet IDs or WhatsApp credentials. Configure real values before enabling external delivery.

## Organization setup

1. Sign in as an owner or administrator and open Organization.
2. Complete Business and delivery settings with the issuing legal name, address, currency, invoice series, tax label/rate and payment instructions.
3. Assign employees to a reporting manager. Their documents go to that active manager; otherwise they go to organization owners/administrators. Overdue approvals escalate to owners/administrators.
4. Enable the required delivery channels. Disabled channels do not create successful-looking sends.

Employees use voice to report actual circumstances. The source challan remains a supplier document. Managers create customer billing drafts from explicit charges in Delivery documents > Customer billing. Issuing assigns a transactionally unique number. Issued records are immutable; full credit notes preserve the original invoice. Credit an invoice before undoing its delivery. Tax configuration is supplied by the issuing business; this is not jurisdiction-specific tax filing or e-invoicing integration.

## PDF intake

Challan uploads accept JPEG, PNG, WebP and unlocked PDF documents up to 12 MB and 20 pages. PDFs are sent to Gemini with application/pdf, including scanned pages. Corrupt/encrypted/oversized documents are rejected. Damage evidence remains a photo. Replacing a source cancels the pending preview and approval; changing evidence increments the preview version. Neither accepts an earlier confirmation.

## Email / Google Workspace mail

Set BOLO_SMTP_HOST, BOLO_SMTP_PORT (587 by default), BOLO_SMTP_USER, BOLO_EMAIL_FROM and BOLO_SMTP_PASSWORD. Use an account/provider supporting authenticated STARTTLS; a Google Workspace SMTP account can be used when its administrator permits it. Passwords belong in Secret Manager, not public Firebase configuration or browser storage.

The PDF is attached to the manager email. SMTP acceptance is recorded as accepted, not as recipient delivery or reading. An ambiguous timeout becomes uncertain and requires provider reconciliation before an explicit retry.

## Google Sheets

Enable the Sheets API. Share the chosen spreadsheet with the runtime service account and enter its ID in Organization. Records use RAW values, with a stable notification ID in column A. Retries check that ID before appending to avoid duplicate rows and formula injection. No spreadsheet is silently selected from a personal account.

## WhatsApp

Set WHATSAPP_TOKEN, WHATSAPP_PHONE_NUMBER_ID, WHATSAPP_GRAPH_VERSION, BOLO_WHATSAPP_TEMPLATE and BOLO_WHATSAPP_TEMPLATE_LANGUAGE. The approved template must have one document header and no body parameters. A recipient needs a verified member phone number. Configure the official provider webhook at /api/webhooks/whatsapp with WHATSAPP_WEBHOOK_VERIFY_TOKEN and WHATSAPP_APP_SECRET. GET verifies the subscription; POST verifies the SHA-256 HMAC signature before accepting sent/delivered/read/failed receipts. Acceptance alone is not displayed as delivered.

## Deployment

infra/runtime_config.py validates Firebase and private GCS settings before deployment. Non-secret delivery settings are included in the runtime env file. Set BOLO_DELIVERY_SECRETS to existing Secret Manager bindings, for example BOLO_SMTP_PASSWORD=your-mail-secret:latest,WHATSAPP_TOKEN=your-whatsapp-secret:latest,WHATSAPP_APP_SECRET=your-app-secret:latest,WHATSAPP_WEBHOOK_VERIFY_TOKEN=your-verification-secret:latest. The deployment grants access only to those named secrets.

Live voice continues to use the documented single-instance Cloud Run configuration. Job execution, inbox events, reminders and outbound delivery records persist in the database. Database recovery tests and synthetic native-audio evaluations do not replace deployed service-account, real-recipient, load, or human-accent testing.

## Operational role facts

| Role | Additional facts |
| --- | --- |
| Lorry Unloading | Vehicle and unloading location |
| Dock Clerk | Gate pass and seal condition |
| Mandi Trader | Net kilograms and produce grade |
| Grain Weighbridge | Gross and tare kilograms; net weight calculated deterministically |
| Dispatch Lead | Vehicle and destination; outbound movement |
| Pharmacy Stockist | Batch and ISO expiry date for every source line |
| Cold-Chain Receiver | Measured Celsius temperature and temperature condition |
| Returns Clerk | Reason, original reference, and quarantine/return-to-supplier disposition |
| Store Receiving | Receiving location |

Safety-sensitive role flows require manager review. Dispatch and quarantined returns are excluded from inbound item-receipt totals. These are recorded operational movements; integration with regulated pharmacy systems, temperature sensors or external accounting systems is not implied.

## Billing export columns and recovery

Sheets columns A-M are notification ID, task ID, event, supplier, actual received, actual damaged, event amount, document/task status, currency, document kind, document number, invoice ID and original invoice reference. The amount for an invoice or credit-note event comes from that financial document, not the supplier damage claim. Reconcile billing export repairs a matching existing row without appending another. External spreadsheet access still requires real sharing and credentials.

PDF preview rendering requires pdftoppm from Poppler. The production Dockerfile installs poppler-utils; local installations must make pdftoppm available on PATH. Missing or failed rendering shows an open-original fallback rather than a successful-looking blank document.
