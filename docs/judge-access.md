# Judge and demo access

Bolo has real sign-in (Google for organization owners, phone OTP for employees) and no login bypass. Judges and the demo recording use **Firebase test phone numbers**: fixed numbers with fixed codes that sign in normally without sending an SMS.

## 1. Add test phone numbers in Firebase (once, about 2 minutes)
Firebase console → your project → **Authentication → Sign-in method → Phone → Phone numbers for testing → Add**. Add three, for example:

| Person | Role in Bolo | Test number | Code |
|---|---|---|---|
| Priya | Manager (approves) | `YOUR_TEST_PHONE` | `YOUR_PRIVATE_TEST_CODE` |
| Ramesh | Warehouse supervisor (counts, confirms) | `YOUR_TEST_PHONE` | `YOUR_PRIVATE_TEST_CODE` |
| Suresh | Driver (reports arrival, receives POD) | `YOUR_TEST_PHONE` | `YOUR_PRIVATE_TEST_CODE` |

Pick your own numbers and codes; never use real people's numbers. Test numbers only work for sign-in, they never receive SMS.

## 2. Create the organization (owner, once)
Open the app → **Organization** → sign in with Google → create "Sharma Logistics — Hyderabad Dock 1".

## 3. Add the people and connect the ERP
Run against the same store as the gateway (local default: SQLite; deployed: set `USE_FIRESTORE=1` and `GOOGLE_CLOUD_PROJECT`):

```
python scripts/setup_demo_org.py --org-name "Sharma Logistics" --manager "`YOUR_TEST_PHONE`" --supervisor "`YOUR_TEST_PHONE`" --driver "`YOUR_TEST_PHONE`" --erp-url http://127.0.0.1:3001
```

It creates or finds the Firebase users for those numbers, adds them to the organization (Ramesh and Suresh report to Priya), and connects the organization to the demo web ERP that Bolo operates through its UI. It prints a summary. Re-running it is safe.

## 4. Sign in
`/login` → **Employee** → enter a test number → enter its fixed code. Ramesh and Suresh land on the voice workspace; Priya lands on the manager console.

## For the submission form
"Judge logins (Firebase test numbers, no SMS): Driver `YOUR_TEST_PHONE` / code `YOUR_PRIVATE_TEST_CODE` · Supervisor `YOUR_TEST_PHONE` / code `YOUR_PRIVATE_TEST_CODE` · Manager `YOUR_TEST_PHONE` / code `YOUR_PRIVATE_TEST_CODE`."

Remove or rotate these test numbers after judging.
