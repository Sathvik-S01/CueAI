# CueAI

CueAI is a local pilot for OpenText Cloud support handoffs. It answers a narrower question than “when was this case last updated?”: **who can act now, and when did their action become available?** An update can recommend a handoff, but it cannot change the confirmed owner or restart the clock.

## Run on Windows

Requires Python 3.12 and a current Node.js LTS. In PowerShell, from this directory:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Push-Location frontend
npm.cmd ci
npm.cmd run build
Pop-Location
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

Open **http://127.0.0.1:8000** and enter the demo. No credentials, ServiceNow session, model download, or external service is needed. The build is served by FastAPI; build the frontend **before** starting the server. For frontend development run `npm.cmd run dev` in `frontend` with the API running on port 8000.

### Try the GTS handoff

The sign-in artwork and shift banner stay still when the system's reduced-motion preference is enabled.

The [sign-in page](http://127.0.0.1:8000/sign-in) accepts provisioned workspace accounts and offers a separate synthetic demo. The case queue, snapshot cards, briefing, analytics and case notifications cover **only active cases assigned to the signed-in engineer**. Within that queue, **Action required** means Support owns the next action. Cases awaiting GTS or a customer are still yours if you remain the assigned engineer. Select a card again or choose **Clear card filter** to restore your active queue.

After the initial build, `.\Start-CueAI.ps1` starts the local app again. Use `-Port 8080` if port 8000 is occupied.

1. In **My active cases**, find **CS-10422 – Archive connector misses nightly jobs**, waiting for GTS.
2. Open the case and simulate a response. Inspect the classification, evidence and recommended owner. The confirmed owner should **still be GTS**.
3. Confirm Support as the next owner using the response as evidence. Check the timeline, shift briefing and notification history. The start of the Support interval is the **source update time**, not the later confirmation time.
4. Add an FYI note. The timer should continue, not restart. Hand the case to another team or resolve it to close the interval.

There are 24 synthetic seed cases, including peers' cases and resolved records that are deliberately excluded from the demo engineer's queue. Each demo session has its own persistent SQLite database for its 12-hour lifetime. Reset affects only that demo. Do not enter real information into a demo.

## Architecture and assumptions

| Area | Implementation and boundaries |
|---|---|
| Console | React, TypeScript, Vite, Tailwind, Lucide and Recharts. The console reads the API, not a second frontend dataset. |
| Lifecycle | FastAPI and SQLAlchemy. Cases, source events, analysis snapshots, append-only handoff records, timer segments and notifications are persisted. Decisions include actor, reason, event link, effective and confirmation times. |
| Time | Store UTC. Actionable Age counts Support-owned open work; customer/partner waiting is not charged to engineers. Cumulative business time uses Mon–Fri 09:00–17:00 UTC, without holidays. SLA is a separate clock; manual cases get demo deadlines of 4/12/24/48 hours for P1/P2/P3/P4. |
| Reminders | A single-process scheduler checks once per minute while the app runs. Threshold breaches and SLA notifications use stable keys; read status is persistent. No email, Teams or external messaging. |
| Briefing and analytics | Personalized briefing uses stored ownership and shift boundaries (initial lookback: 12 hours). The reporting API includes ownership frequency, actual update counts and newly overdue intervals per UTC day. Historical delay reports use current thresholds, not claimed historical policy. |
| AI | Offline rules or local Ollama; classifications are advisory. Pydantic checks model fields, enums, lengths and confidence. Model evidence must be quoted from the update. Low confidence is flagged; even confident recommendations require a human handoff. No model tools, credentials or write permissions. |
| Storage | Persistent operations data uses versioned Alembic migrations; temporary demo databases use the same SQLAlchemy metadata. Authentication lives in a separate local directory database. Server startup migrates the operations database. SQLite is the validated deployment; PostgreSQL deployment needs driver, configuration, migration and concurrency testing. |
| Acquisition | The independent ServiceNow component only parses a **synthetic HTML fixture**. It verifies the caller's expected account ID against the visible signed-in account and requires the personal active-case list. It checks each visible row's assigned account ID and current status before reading allowlisted case fields. Other assignees and non-active states are skipped; missing or ambiguous scope data stops the extraction. The account ID is not included in exported records. No live browser, polling, writes, or internal endpoints. Approved historical file imports remain a separate manual workflow. |

### Local accounts and configuration

For an empty, persistent non-demo workspace, provision accounts using the interactive command below. No default administrator password exists.

```powershell
.\.venv\Scripts\python.exe -m backend.provision pilot --role admin --group "Cloud Support"
```

All roles, including administrators, have the same personal active-case scope on case APIs. Group membership does not grant case access. Resolving a case removes it from the workspace without deleting its stored audit history. Administrative import approval remains separate. Demo sessions never open the persistent operations database. Local passwords are salted and hashed with scrypt; browser cookies carry expiring random session handles and the directory stores only their digests.

| Environment variable | Purpose |
|---|---|
| `CUEAI_HOME` | Private directory for SQLite files; defaults to `%LOCALAPPDATA%\CueAI` on Windows, outside the project. Use a user-restricted, encrypted location. |
| `CUEAI_OLLAMA_MODEL` | An already-installed **local** model name. Only built-in synthetic simulator messages are eligible for the model. Traffic stays on `127.0.0.1:11434`, without an HTTP proxy. Unavailable/malformed model responses produce an explicitly labelled rules fallback. Manual and imported content never goes to the model. |
| `CUEAI_APPROVED_IMPORT` | Set to `1` only after organizational approval; applies to non-demo admins. |
| `CUEAI_IMPORT_KEY` | Site-managed secret of at least 32 characters for keyed pseudonymization. Set outside source control; rotating it changes pseudonyms. |
| `CUEAI_SERVICENOW_ORIGIN` | Exact approved HTTPS instance origin, e.g. `https://your-instance.service-now.com` (no path or credentials). Enables record links in reviewed scoped snapshots, **not** live scraping. Removing or changing the origin hides previously captured links to that instance. |
| `CUEAI_HTTPS`, `CUEAI_ALLOWED_HOSTS` | Set `CUEAI_HTTPS=1` for Secure cookies behind an approved TLS proxy; explicitly list permitted hostnames, separated by commas. The default configuration is for loopback only. |

### Historical data and retention

**Read-only boundary:** The scraper parses supplied HTML as inert text. It does not connect to ServiceNow, load embedded resources, run scripts, click buttons, submit forms, or hold ServiceNow credentials. Import approval, notes, ownership changes and resolutions affect only CueAI's local database. A **Visit case** click is separate: it opens the user's browser, where ServiceNow enforces that user's permissions. For deployment-level assurance, deny ServiceNow network egress from the CueAI backend. Do not enable a future live connector without separately verified ServiceNow-side permissions that deny create, update and delete operations; HTTP method restrictions alone are not sufficient.

**Open a ServiceNow case from Overview.** For a case with a captured link, **Visit case in ServiceNow** opens the record in a new tab; the case number still opens CueAI's timeline. ServiceNow handles its own sign-in, MFA and permissions. In the demo the same action has a **Demo** badge and opens a local preview, never ServiceNow. Outside the demo, cases without a verified link have no external action.

To exercise the offline flow, use the existing approved-import settings above and a non-demo admin account. In **Import**, select an approved, scoped `.html` snapshot conforming to [the fixture](./scraper/sample.html); its visible signed-in identifier must match the CueAI account. Review the record and destination, then approve. For a synthetic check, use a test account named `fixture-user-01` and an origin under `.example`, not a live tenant. Do not upload full session dumps. Only the visible case-number anchor is considered, **after** assignment and active-status checks. Classic `sn_customerservice_case.do?sys_id=…` and direct Workspace/CSM record routes are supported. Links must resolve to the configured origin; only the record locator is retained, not fragments or list/session parameters. Unsupported destinations are rejected rather than guessed. The retained operational link identifies a real record and must be treated as confidential; it is not included in synthetic pattern exports. CSV/XLSX historical imports still discard URLs.

**Use approved exports only.** An administrator uploads CSV or a single-sheet XLSX, reviews the sanitized batch, then explicitly approves ingestion. Limits: 500 rows, 1 MB upload, 5 MB decompressed workbook. The original workbook is not saved by CueAI's import pipeline. The OS and deployment must still protect temporary upload storage.

```csv
case_number,product,priority,owner,classification,timestamp,team
TRAINING-01,OTDS,P2,GTS,WAITING,2025-01-15T10:00:00Z,GTS
TRAINING-01,OTDS,P2,Support,ACTION REQUESTED,2025-01-15T14:42:00Z,GTS
```

The first five columns are required. Owner is the recorded next-action team, not the update author. Products, teams, priorities and labels use controlled vocabularies. Use timezone-qualified ISO timestamps. Missing timestamps use observation time and are marked estimated in event analysis. Unknown categories fail validation. Names, titles, hostnames, tenants, work notes, credentials and other free text are **discarded**, not passed through a best-effort redactor. Case numbers become keyed pseudonyms; update text is reconstructed from safe templates. This deliberately sacrifices narrative fidelity. Batch and event deduplication make reimports safe. Sanitized data remains confidential.

An authorized local operator can generate a separate synthetic CSV from an approved batch with `python -m backend.patterns BATCH_ID new-training.csv`. This retains category and handoff order but creates new identifiers, priorities, products and dates. Keep derived patterns inside the approved evaluation boundary.

Expired demo databases and sessions are removed on the scheduler sweep. Unapproved batches expire after one day. Persistent operational cases are not deleted without an approved policy. To preview retention cleanup, run `python -m backend.retention --days 90` with the project interpreter; `--apply` deletes eligible resolved cases, their associated history, and expired reviewed batches. Respect legal holds, backups and local policy before applying it.

## Verification

```powershell
.\.venv\Scripts\python.exe -m pytest -q backend
.\.venv\Scripts\python.exe -m backend.evaluate
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m alembic check
Push-Location frontend
npm.cmd test
npm.cmd run build
Pop-Location
```

The labelled evaluation set is a **14-message synthetic smoke benchmark** covering all seven classes. Run with the model variable unset to evaluate rules, or set it to evaluate the configured local pipeline (which may fall back). It is not evidence of 90% field accuracy, reduced time to resolution, or model quality on real cases.

## Delivery status

- **Implemented for the local pilot:** isolated synthetic demos, manual case activity, structured import review, offline DOM fixture tests, advisory classification, confirmed handoffs, deterministic clocks, in-app notifications, briefings, reporting, local accounts, role checks and migration baseline.
- **Blocked on organizational approval:** attended ServiceNow extraction, browser selector validation against permitted test records, live synchronization/polling, historical-data evaluation and any enterprise AI endpoint. No live scraper can be enabled by an environment toggle. A future live connector must start in the authenticated **assigned to me + active** list (never download a team/global list and filter it locally), bind scope to the verified session rather than a user-supplied target, and recheck identity, assignment and active state before extracting details on every record/page. No historical or team scraping mode is permitted.
- **Pending production rollout:** corporate identity integration, deployment-specific TLS/at-rest encryption and backup policy, external retention/legal-hold controls, configurable regional calendars, trained/evaluated classifiers, multi-worker scheduling, production load and accessibility audits, and a controlled pilot measuring field accuracy and TTR. Run one loopback worker with synthetic data until those deployment controls are established.
