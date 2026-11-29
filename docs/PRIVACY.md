# Privacy and data handling

> **Legal compliance (for example with India's Digital Personal Data Protection Act, 2023) is not
> guaranteed by this code. A proper legal and privacy review is required before any real patient
> data is collected.**

## What is stored

Firestore, under `users/{uid}`:

| Location | Content |
|---|---|
| `users/{uid}` | `created_at`, `consent` (version and time), optional `display_name` |
| `users/{uid}/assessments/{id}` | date, model and guideline versions, entered values in canonical units, results and factors, doctor-visit level and reasons, suggested checks, report text and which writer produced it, flags |

Firebase Authentication separately holds the email address, password hash or Google account link.
No phone number, address or government ID is requested.

## Controls

| Control | How |
|---|---|
| Sign-in on every private request | Firebase ID token verified with revocation check |
| Identity | Only the `uid` from the verified token; ids in request bodies are rejected |
| Isolation | Every repository call is scoped to `users/{uid}`; another user's record looks missing (404) |
| Direct database access | Firestore rules deny all client reads and writes |
| Consent | Required before an assessment; version and time stored |
| Email verification | Required before a normal assessment is saved. An emergency record is saved for a consented user even if unverified |
| Not saving | "Save this assessment" can be switched off; nothing is written |
| Deletion | A single record, or the account with all records and the Firebase Auth user |
| Immutability | Saved records are never recalculated or updated |
| Logs | Request id, method, route template, status and duration only. No bodies, values, user ids or record ids. Unhandled errors log the exception type only |
| Transport | Outside local mode, plain HTTP is refused and HSTS is sent |
| CORS | One configured frontend origin |
| Rate limit | `POST /assess`, per user, in memory (per server process) |
| Browser | Sign-in is kept for the tab session only; health data is not written to browser storage |
| Outside hosts | The pages load fonts from Google Fonts and two background videos from a CloudFront address. Those hosts see the visitor's IP address and browser details. No answers or results are sent, and `no-referrer` hides which page is open. Host these files yourself before real use |
| Training | Stored records are not used to train models. No code path reads them for training |
| Language model | Gemma runs locally by default. Its input is the report data: bands, factor wording (which includes some entered values such as age or BMI), advice and checks. No name, email or uid |

## Not covered by this code

- Encryption keys, backups, retention schedules and access control for the people who operate the
  database. Operators with project access can read stored data.
- An automatic retention period: records stay until the patient deletes them.
- Audit logging, breach handling, data-processing agreements, data residency.
- Distributed rate limiting and denial-of-service protection.
- If `OLLAMA_URL` is pointed at a remote machine, report data leaves the server. Keep it local or
  review that transfer.
