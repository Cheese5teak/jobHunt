# JobSearchAgent

The local dashboard supports manual job import, mock evaluation, document editing and application tracking in Canadian French and English. The discovery CLI runs without candidate files, API keys or a running server. FastAPI still validates private candidate files on startup. Gmail alert import and employer enrichment are opt-in. Production AI, job-board scraping, email sending and submissions are disabled.

## Windows PowerShell setup

Run from the repository root with Python 3.11+ and Git. The lock was tested on Windows with Python 3.11.9. Keep an existing compatible virtual environment. If the Windows Store alias fails, use the full path to an installed Python interpreter.

```powershell
if (!(Test-Path .venv)) { python -m venv .venv }
$python = ".\.venv\Scripts\python.exe"
& $python -m pip install -r requirements.lock
& $python -m pip check
if (!(Test-Path .env)) { Copy-Item .env.example .env }
```

Installation needs packages from a local cache or package index. For offline installation with a populated wheel directory, use `& $python -m pip install --no-index --find-links .\wheels -r requirements.lock`. Direct dependencies are in `requirements.txt`. The lock includes test dependencies.

## Local configuration

Restore your private `candidate/profile.json` and `candidate/preferences.json` from your own backup before startup. See [candidate notes](candidate/README.md). The tests and migrations work without those files. Environment variables override the root `.env`. Relative paths resolve from the repository root.

- `CANDIDATE_PROFILE_PATH` and `CANDIDATE_PREFERENCES_PATH` point to local JSON files. The schemas in `app/schemas.py` require unique fact IDs, factual sources, both Canadian locales, manual approvals and valid budget limits.
- `DATABASE_URL` defaults to `sqlite:///./data/jobsearch.sqlite3`. Keep private files and any custom database paths outside Git. Back up existing databases before upgrading.
- `APP_HOST` defaults to `127.0.0.1` and accepts only loopback hosts. `APP_PORT` defaults to 8000. Keep `ENABLE_PAID_AI=false` and leave provider fields blank.

## Migrate and start

```powershell
& $python -m alembic upgrade head
& $python -m alembic current
& $python -m app.main
```

Expect revision `0006 (head)` after upgrading. Startup validates both candidate files without logging their contents. In another PowerShell window, run `Invoke-RestMethod http://127.0.0.1:8000/health`. The JSON response is `{"status":"ok"}`. This checks process liveness only. Use Ctrl+C to stop the server.

## Browser dashboard

After starting the server, open [http://127.0.0.1:8000/](http://127.0.0.1:8000/). If a previous server still returns 404 at the root, stop it with Ctrl+C and restart from the repository root. The API documentation routes, including `/docs`, remain disabled. Keep `ENABLE_OPENAI_SMOKE=false` and `ENABLE_PAID_AI=false`. No API key is needed.

1. Select **Importer une offre** and paste the posting, employer, title and original HTTP(S) link. Optional salary fields are annual base pay in CAD. Use **EN** to switch languages. Search by title, company or location and filter by status or posting language. Statistics count all jobs, scored jobs, confirmed submissions and current interviews.
2. Select a posting and use **Évaluer** to see simulated scores, evidence and review flags. **Générer les documents** creates or reuses the local package. Use **Documents** to select, preview, edit, save or download a UTF-8 text file. The editor counts the signature toward the 159-word limit. No DOCX export is included.
3. In **Suivi**, record a next action and due date. Move a draft through **À réviser** and **Approuvée** after reviewing the exact version. Edits invalidate approval. Use the original posting link for any manual application. Only confirm **Envoyée** after submitting it yourself. The dashboard logs local status changes and sends nothing. Submitted packages are read-only in the dashboard.

Use a trusted local machine. The loopback dashboard has no user login. Keep private data, SQLite and `output/applications/` together. Revision 0006 adds a nullable preparation result to each application. Back up `data/cvs/` along with the database and drafts. No billing, discovery or scheduling setup is required.

## Batch 3A | Discovery diagnostics and local application practice

### Check Gmail yield

Open **Discovery → Filters and diagnostics → Preview counts** after Gmail setup. This read-only action uses the account profile and paginated [Gmail message IDs](https://developers.google.com/workspace/gmail/api/reference/rest/v1/users.messages/list). It fetches no bodies, shows only counts and leaves checkpoints unchanged. Large queries can take time (up to 100 pages of 500 IDs per stage). Keep a narrow date range.

- A zero first count means no matches for the query and labels. Try `newer_than:30d` with **Ignore label IDs** to isolate a label issue. A label inside the query still applies. Blank fields default to `.env`. Page overrides also apply to **Discover jobs** until reloading. Save lasting changes in `.env` and restart.
- Compare counts after sender and subject filtering. These safeguards stay enabled. The incremental count includes one day of overlap. **Already processed** counts IDs inside that window. Changed filters, including the expanded bilingual subject list in this version, start a separate checkpoint. Previously processed IDs remain deduplicated.
- **Discover jobs** reads matching alerts. **Last scan** separates IDs encountered, previously seen messages, fetched messages, rejected headers, unsupported formats, parsing errors, extracted listings and incomplete listings. Counts can overlap. A single message can contain several jobs. Review errors and the batch limit before interpreting partial counts. Older reports gain diagnostics on the next sync.
- Expand incomplete leads to check missing fields, excerpts and links. Unlabelled snippets, truncated descriptions and labelled descriptions shorter than 100 characters need manual completion or the existing authorized enrichment action. A non-board URL remains unverified. The assistant never follows it.

### Try a local application

Stop the previous server with Ctrl+C. From the repository root, with the base environment installed, run the following in PowerShell. No database changes are needed at revision 0006.

```powershell
$python = ".\.venv\Scripts\python.exe"
& $python -m pip install -r requirements-browser.lock
& $python -m pip check
& $python -m alembic current
& $python -m app.main
```

The optional lock adds Playwright 1.66.1 and greenlet 3.5.6. Use installed Microsoft Edge on Windows. Only if Edge is absent, install it before startup with `& $python -m playwright install msedge`. This [browser installation](https://playwright.dev/python/docs/browsers) is system-wide and may replace an existing installation. No separate Chromium download is needed. Browser tests require Edge when Playwright is installed. Without Playwright the dashboard still works, practice reports blocked and browser tests skip.

1. Open [JobHunt](http://127.0.0.1:8000/) and expand **File de préparation / Preparation queue**. Choose a job with FR + EN letters, or import a synthetic junior developer role in Montréal with a full description, an example.invalid HTTPS listing URL and a supported language. Process it and prepare deferred jobs if needed. Missing CVs leave attachment disabled.
2. Select **Candidature assistée / Assisted application**. Check the destination, language and CV. Expand **Private answers**, enter only confirmed values, tick confirmation and save. Blank entries remove saved values. A verified profile name can supply the default. Keep sensitive declarations out of free text. The registry is local plaintext in Git-ignored `data/application-answers.json`. Use a trusted single-user machine and one server process.
3. Review the simulated letter. Edit through **Review** first if needed. Select **Letter reviewed · Open Edge** and confirm. Inspect the prefilled controls and handle unknown questions and declarations manually. The [separate browser context](https://playwright.dev/python/docs/browser-contexts) uses an in-memory practice form, offline networking, disabled page scripts and no personal browser profile. The displayed practice URL works only in that session. There is no submit control.
4. Choose **Finish practice and next** or **Skip and next**. Closing Edge early and refreshing allows reopening with saved answers. Unsaved browser edits are discarded. SQLite retains session status, field names and a version digest. A reviewed version cannot reopen until inputs change. Review never records a submission. Only use the existing manual tracking confirmation after an actual external submission.
5. For a synthetic run without personal files or Gmail, run `& $python -m pytest -q tests/evaluation/test_assistance.py tests/discovery/test_alerts.py`. Tests use temporary storage and headless Edge.

No live employer form has been authorized. Logins, MFA, CAPTCHAs, eligibility questions and submission stay manual. Never send simulated materials.

## Batch 2 | Preparation queue

Stop the old server, back up SQLite, then run the [migration and startup commands](#migrate-and-start). Open [the dashboard](http://127.0.0.1:8000/). Keep both paid switches off. No new dependencies or Gmail permissions are needed.

1. Open **File de préparation / Preparation queue**. Register your French and English PDFs. JobHunt copies them to ignored `data/cvs/fr-CA.pdf` and `data/cvs/en-CA.pdf`. The app checks size (12 MiB maximum), PDF header, object markers and end marker. Verify the contents and language yourself. Replacing a registration replaces the local copy. The original source file stays untouched.
2. With automatic mock preparation checked, import a job or use **Discover jobs**. Complete a partial lead in Discovery to pass it through validation and deduplication. The switch is stored in this browser and applies only to these dashboard actions. Direct API callers opt in with `?prepare=true`. No scheduling occurs. Jobs imported by CLI or with preparation off appear as pending.
3. Process up to 100 pending jobs per click. Filters apply to each batch. Use the per-job action for one listing, **Prepare deferred jobs** for weaker matches, or **Retry failed** after correcting a failure. Restarting the server retains results. A run interrupted before saving leaves work pending. Changed inputs invalidate the preparation result. Unchanged evaluations and draft versions are reused.
4. Open **Review** for editable mock letters. Both languages are generated. English postings open English first, with French as the fallback. An explicit CV language request can override PDF selection independently. Confirm ambiguous instructions yourself. The PDF download is the registered CV. The editable résumé is a separate simulated text draft. Only manual tracking records submission. **Never send a simulated draft.**

### Targeting and evidence

The existing score and preference checks drive prioritization. High and standard use the evaluation bands. Lower scores, seniority, role and location concerns can defer a job as a stretch. Optional `search.role_terms` in preferences replaces the default bilingual software-title keywords. Confirmed exclusions and explicit unmet requirements stop preparation. Unknown salary and ranges crossing the target remain eligible. Review any missing data. Eligibility or credential uncertainty requires input. Missing PDFs or unverified facts can leave letters available for editing while the queue asks for input.

Use the optional `verified_fact_ids` list in your private profile to identify individual facts you have checked. Only use `verification_status` set to `verified` when all facts have been verified. Letter claims require a known source and verification. Other selected facts appear as separate review notes. For bilingual postings the mock mentions both languages only when both proficiency settings explicitly indicate a working level, such as B2, C1, C2 or fluent. Nothing verifies the truth of candidate statements automatically.

### Verify offline

```powershell
$python = ".\.venv\Scripts\python.exe"
& $python -m pytest -q tests/evaluation/test_preparation.py
& $python -m pytest -q
```

With the server running, inspect queue counts in another terminal without printing candidate records.

```powershell
(Invoke-RestMethod http://127.0.0.1:8000/api/preparation).items | Group-Object status | Select-Object Name,Count
```

## Batch 1 | Optional Gmail alert discovery

Run the migration above first. Manual import works with Gmail disabled. Do not retry the outstanding OpenAI request.

### Connect one account

1. Follow Google's [Gmail quickstart](https://developers.google.com/workspace/gmail/api/quickstart/python) for project setup. Enable Gmail API, configure OAuth consent, add your own account as a test user if applicable, then create an OAuth **Desktop app** client. Skip the sample Python package installation. This project uses its locked HTTP client.
2. Run `New-Item -ItemType Directory -Force data\gmail` from the repository root. Save the downloaded client JSON as `data\gmail\credentials.json`. Keep this directory private. It is Git-ignored. The refresh token is stored in plaintext in `token.json` there. Protect the directory with your OS account permissions. Access tokens stay in memory.
3. Add the following settings to your local `.env`. A dedicated Gmail label is recommended. Change the example query to match your mailbox. You can also set `GMAIL_LABEL_IDS` to comma-separated [Gmail label IDs](https://developers.google.com/workspace/gmail/api/reference/rest/v1/users.labels/list). All specified labels must match.

```dotenv
GMAIL_ENABLED=true
GMAIL_QUERY="label:JobAlerts newer_than:30d"
GMAIL_LABEL_IDS=
ENABLE_PAID_AI=false
ENABLE_OPENAI_SMOKE=false
```

4. Stop the previous server with Ctrl+C. From PowerShell run

```powershell
$python = ".\.venv\Scripts\python.exe"
& $python -m alembic upgrade head
& $python -m app.discovery.gmail
& $python -m app.main
```

Sign in to your own account in the browser during the second command. The [desktop flow](https://developers.google.com/identity/protocols/oauth2/native-app) uses PKCE, a random state and a temporary loopback callback. The sole [gmail.readonly scope](https://developers.google.com/workspace/gmail/api/auth/scopes) can read the entire mailbox. Labels and queries restrict what the app selects. Google does not limit this permission to one label. If consent expires or the dashboard reports `oauth_reconnect`, reconnect with the same command. To disconnect, disable Gmail in `.env`, restart, revoke access in your Google account and remove the local token. The app does not change messages or labels.

### Discover and complete leads

Open **Découverte · Alertes Gmail / Discovery · Gmail alerts** and select **Découvrir des offres / Discover jobs**. Authorization status reflects the local files. The sync verifies access. Only the button starts synchronization. The panel reports the last attempt, new leads, imported jobs, duplicates, pending leads and source errors. New lead counts include leads promoted immediately. Duplicates include repeated messages and listing links. Pending leads reflect the current queue.

- Gmail [search](https://developers.google.com/workspace/gmail/api/guides/filtering) combines your query with sender-domain and subject filters. The app reads matching LinkedIn, Indeed and Glassdoor alerts, checks headers again and parses plain text or HTML locally. It stores extracted fields, source, first Gmail ID and discovery time, without archiving full messages or attachments. Treat links and claims as unverified. No link is followed automatically.
- Each completed scan saves a checkpoint per mailbox and filter combination, with a 24-hour overlap. Processed IDs prevent repeat downloads. The default limit is 500 new messages per scan. If you see `batch_limit`, run again to continue. Failed scans retain the last successful checkpoint. Older, newly labelled messages may require a changed query for a fresh scan. Current templates are heuristic. Unrecognized alerts, nonstandard tracking links or subjects outside the filters may require manual import.
- Expand a lead to inspect the original link and correct missing fields. Snippets remain separate. Only a supplied full description with title, company and safe HTTPS listing link qualifies for promotion through normal validation and deduplication. Use **Importer cette offre** to complete it manually. Complete dashboard imports follow the preparation switch. Nothing is submitted.

### Optional employer enrichment

No endpoints are authorized by default. Only configure an endpoint if you have verified permission, terms, retention rules and request limits for this use. In ignored `data/gmail/enrichment.json`, map an exact original or application URL to a separately approved endpoint. This inactive example uses reserved example domains.

```json
{
  "https://careers.example.org/jobs/123": {
    "allowed": false,
    "permission": "Replace with a dated reference to the actual permission",
    "host": "careers.example.org",
    "endpoint": "https://careers.example.org/api/jobs/123",
    "format": "json",
    "interval": 5
  }
}
```

Set `allowed` to true only for the verified mapping. The enrichment button uses the saved lead URL as a lookup key. It sends a GET only to the configured HTTPS endpoint. Use `json` for one object with a string `description` and optional `title`, `company_name`, `location`, `language`, or `jsonld` for a single employer page with one top-level JobPosting object. Host intervals are in seconds, minimum one, shared in the running process. Two attempts maximum, 5-second connect and 15-second read timeouts, 40-second overall check and 2 MiB response limit. Redirects, blocked responses, CAPTCHA signals and restricted job boards stop enrichment. Complete the lead manually if access fails. No browser automation, employer login or provider key is used.

## Offline checks

```powershell
.\.venv\Scripts\python.exe -m pytest -q
git check-ignore candidate/profile.json candidate/preferences.json .env data/jobsearch.sqlite3
git status --short
```

Pytest uses synthetic fixtures, temporary databases and an in-process client. All four private paths should appear in the ignore check. Never commit a private profile, preferences, environment file, database, CV or bootstrap archive.

The original `scripts/validate_bootstrap.py` is an optional integrity check specific to the supplied bootstrap files. It assumes the original preference values. Use pytest for application tests.

See [ROADMAP.md](ROADMAP.md) and [STATUS.md](STATUS.md) for the review gate and open decisions.

## Offline discovery

Keep imported files in the Git-ignored `data/imports/` directory or outside the repository. Inputs and the database may contain private URLs. Keep them on local storage. Never put credentials in posting links. The importer stores original evidence locally and never fetches the supplied URLs.

### Disposable PowerShell session

Run this block from the repository root in a fresh PowerShell window. The process-level `DATABASE_URL` overrides `.env` for Alembic and discovery. Close the window afterwards to discard the override. The demo creates a new ignored directory each time.

```powershell
$python = ".\.venv\Scripts\python.exe"
$demo = "data/imports/" + [guid]::NewGuid().ToString("N")
New-Item -ItemType Directory -Path $demo -Force | Out-Null
$env:DATABASE_URL = "sqlite:///./$demo/demo.sqlite3"
& $python -m alembic upgrade head
& $python -m alembic current
& $python -m app.discovery.cli --help

$record = @{
    company_name = "Example Software"
    title = "Développeur"
    original_url = "https://example.invalid/jobs/123?utm_source=demo"
    source = "sample:board-a"
    external_id = "123"
    posted_at = "2026-12-18"
    language = "fr-CA"
    location = "Montréal, Québec"
    work_arrangement = "hybride"
}
$record | ConvertTo-Json | Set-Content "$demo/meta.json" -Encoding UTF8
$record.description = "Développement logiciel."
$record | ConvertTo-Json | Set-Content "$demo/job.json" -Encoding UTF8
& $python -m app.discovery.cli import-json --file "$demo/job.json" --dry-run
& $python -m app.discovery.cli import-json --file "$demo/job.json"
& $python -m app.discovery.cli import-json --file "$demo/job.json"
Set-Content "$demo/body.txt" -Encoding UTF8 -Value "Développement logiciel et tests."
& $python -m app.discovery.cli import-text --file "$demo/body.txt" --metadata "$demo/meta.json"
& $python -m app.discovery.cli list-jobs --limit 20
```

Expect a simulated creation, one committed creation, one unchanged replay and one update. Listing returns internal IDs, locale and observation times only. To use the configured database in a normal session, run the same migration and CLI commands without the demo override. Back up an existing database first. Never downgrade a working database.

### Input and results

- Supply a UTF-8 JSON object or an array of objects. Required fields are nonblank `company_name`, `title`, `description` and an absolute HTTP(S) `original_url`. For text import provide the description in the UTF-8 file and one JSON object without `description` in the metadata file. Text is treated as inert data. Set `description_format` to `html` only for HTML input.
- `source` defaults to `manual`. Supply a stable namespace such as `provider:board-a` whenever IDs are tenant-specific. Use the same namespace on replay. Use a string for `external_id` or omit it if unknown. Omit unknown optional fields or use null.
- Optional fields include `posted_at` and `updated_at` (ISO date or datetime), `location`, `employment_type`, `work_arrangement`, `language`, `salary_min`, `salary_max`, `salary_currency` (three letters) and `salary_period`. No salary conversion or language detection occurs. An amount without a currency stays in source evidence only.
- Limits per file default to 5 MiB and 500 records. Override with `DISCOVERY_MAX_BYTES` and `DISCOVERY_MAX_RECORDS`. Invalid JSON or exceeded file limits stop the import before writes. Individual records use independent transactions. Dry-run rolls back the entire batch, including simulated ID assignments.
- JSON reports include zero-based record indices, safe categories, outcome counts, run times and advisory duplicate flags. Exit code 0 means success, 1 means one or more rejected records or a partial source failure, and 2 means a fatal argument, file, configuration, database setup or source failure. Check `$LASTEXITCODE` immediately after each command.
- Canonical URLs and namespaced external IDs resolve identity. Conflicting keys require review. Similar fingerprints never trigger a merge. A changed accepted revision keeps its internal ID. Conflicting secondary sources and stale revisions retain separate evidence without replacing the primary content.

### Live sources

Lever is selected for permission review only. Only Gmail and explicitly configured employer enrichment can use live discovery transports. Before enabling a provider, record official documentation and terms URLs, review date, endpoint, intended use, explicit permission, authentication, tenant limits, pagination, rate limits, attribution, storage and redistribution rules, access restrictions, proposed implementation and unanswered questions. Present the record for candidate approval. Obtain separate approval for any live smoke test.

## Phase 3A offline AI infrastructure

Paid execution is disabled by default. Keep `ENABLE_PAID_AI=false`. Install the approved SDK from the lock. No API key is needed. The FastAPI startup checks are unchanged. Manual discovery accepts revisions 0002 through 0006. AI audit records require at least 0003. Evaluation persistence requires 0004. Run the upgrade in the setup section before using the service.

```powershell
$python = ".\.venv\Scripts\python.exe"
& $python -m pytest tests/ai -q
& $python -m pytest -q
& $python -m pip check
& $python -m alembic heads
& $python -m pip install --disable-pip-version-check --no-index --dry-run -r requirements.lock
```

### Service contract

- See the synthetic factory in [tests/ai/conftest.py](tests/ai/conftest.py) and [service tests](tests/ai/test_service.py). Build `Configuration` with an agent-to-`ModelConfig` map and a tuple of versioned `Price` entries. `Configuration.model_validate_json` accepts serialized configuration. Use ISO dates, exact decimal strings and HTTPS pricing references. USD pricing requires a dated CAD per USD rate. No real model, price or exchange rate is configured.
- Inject `MockProvider` into `AIService(engine, settings, configuration, provider)`. Call `service.run(task, OutputSchema)` with a Pydantic model class. The default mock returns a synthetic boolean field named `ok`. Supply `Reply` fixtures or typed failures to exercise other contracts. Provider attempts, durations, statuses and the final attempt's usage are available in the result. Handle `reconciliation_required` even after a successful retry.
- Only the eight known prompt identifiers are accepted. The shared instructions and selected prompt are read from UTF-8 files, joined in that order and hashed with SHA-256. Task data, locale and fact IDs are sent separately as untrusted JSON. No actions are executed. Pass only relevant facts, never full profiles, private motivations or credentials. The service never loads candidate records. An output schema establishes shape, not factual provenance.
- Caching defaults off. Opt in with `Task(cacheable=True, ...)` only for reviewed, non-secret data. The per-service memory cache holds up to 64 validated results of at most 64 KiB each. Sensitive-looking input and output skip caching. Pattern screening cannot identify every secret. Nothing from the result cache is written to disk. Use `bypass_cache=True` to evict and refresh one entry or `service.cache.clear()` to clear all. Cache hits incur zero new usage. Include the candidate fingerprint and job hash whenever applicable and bump schema versions when validation semantics change.

### Simulated spending and records

The SQLite `agent_runs` table records an attempt per row, with a common run ID. Attempt zero records cache hits or preflight configuration failures. Job association is optional. Metadata includes pricing and prompt hashes, status, bounded error categories and usage. Keep the database private. Prompts, task data, API credentials and model output are excluded. Records persist until the private database is retired. Use a disposable database for simulations.

- The UTC calendar month uses the lesser of CAD 50, `MONTHLY_BUDGET_CAD` and `MONTHLY_HARD_LIMIT_CAD`. The CAD 100 ceiling cannot raise the operational cap. There is no carryover. Values are integer millionths of CAD, rounded upward per attempt after decimal conversion.
- SQLite `BEGIN IMMEDIATE` serializes the spending check and reservation. The maximum uses both token bounds and the higher applicable input rate. Each retry needs a fresh reservation. A maximum of three attempts is supported with injected backoff. The mock can simulate timeouts. Future transports must enforce timeouts internally because elapsed-time checks cannot stop a blocking call.
- For a month, sum settled accounted amounts and the estimates of reserved and held attempts. Known usage is charged even for invalid output or refusal. Missing or invalid usage keeps a hold. A failed settlement leaves the committed reservation in place. Review held, interrupted and overrun records manually. No automatic expiry or manual write interface is provided. Historical charges remain intact on cache hits.
- Local estimates cannot guarantee provider billing limits. Production requires reliable input bounds, approved prices and currency conversion, appropriate provider controls and separate authorization. See [OpenAI production decision record](docs/phase-3a-openai-v1.md).

## Phase 3B | Simulated Posting Decoder

This CLI uses the central offline AI service and a deterministic, rule-based mock. **Every result is a simulation.** Do not count mock scores in real application recommendations or analytics. No applications, documents or external requests are created. No model or discovery API key is needed. The evaluation commands do not need FastAPI.

### Repeatable demo

Run in a **fresh PowerShell window** from the repository root. The overrides below direct the CLI to a new ignored SQLite file and synthetic configuration. Close the window to discard the overrides before resuming other work. Do not put real candidate files under tests.

```powershell
$python = ".\.venv\Scripts\python.exe"
$fx = "tests/evaluation/fixtures"
$env:DATABASE_URL = "sqlite:///./data/demo-$([guid]::NewGuid().ToString('N')).sqlite3"
$env:CANDIDATE_PROFILE_PATH = "$fx/profile.json"
$env:CANDIDATE_PREFERENCES_PATH = "$fx/preferences.json"
& $python -m alembic upgrade head
& $python -m alembic current
& $python -m app.discovery.cli import-json --file "$fx/job.json"
& $python -m app.evaluation.cli evaluate --job-id 1 --dry-run
& $python -m app.evaluation.cli evaluate --job-id 1
& $python -m app.evaluation.cli evaluate --job-id 1
& $python -m app.discovery.cli import-json --file "$fx/changed.json"
& $python -m app.evaluation.cli evaluate --job-id 1
& $python -m app.evaluation.cli show --job-id 1
& $python -m app.evaluation.cli list --limit 20
```

The first import creates job 1. Dry-run only loads configuration and checks the prefilter. It neither invokes a provider nor writes an evaluation. The first full evaluation records one run. Replaying it returns the same evaluation ID and run ID with `reused=true`. The second import changes the requirements under the same URL. The next evaluation gets a new ID. Expect two history records. Check the newest stored simulation with `show`, which does not recompute stale records. The summaries deliberately omit raw evidence, company names, excerpts, fact IDs and candidate details.

Exit 0 indicates a completed operation including a recorded exclusion. Exit 1 means a failed or invalid evaluation. Exit 2 indicates an argument, configuration, lookup or storage problem. For an existing local database, back it up and run `& $python -m alembic upgrade head` before evaluating. The synthetic benchmark suite runs with `& $python -m pytest tests/evaluation -q`.

### Candidate context and evidence

- The profile optionally accepts `current_employer` for local exact comparison after case folding, Unicode and whitespace normalization. With exclusion enabled and no value, verification is required. Never infer an employer from free-form history.
- A fact may have ISO `start_date` and `end_date` values and a `kind` of `professional`, `internship`, `academic`, `education`, `listed`, `explicit_gap` or `unspecified` (default). Use explicit gaps only for confirmed negative evidence. No dates, tenure, degrees, eligibility or professional registration are inferred.
- The task includes at most 24 matching facts, each projected to its stable ID, relevant skills from a controlled vocabulary, context kind and supplied dates. It includes configured language proficiency and selected posting fields. Task data is limited to 32 KiB of serialized UTF-8. The original source is retained locally. No raw profile prose, contact fields or private employment reasons enter the prompt. The mock cannot find skills described only in prose. Only supply non-sensitive fact IDs and language labels.
- A direct match means matching reported tags, never proof of proficiency. Internships and education remain distinct. The mock recognizes C# and Java as potentially transferable. Azure DevOps does not establish Azure cloud expertise. Q-sql does not establish a dialect. Missing evidence leaves a qualification unconfirmed.
- Every cited fact must exist and be in the request. Excerpts must be exact, case-sensitive substrings of title or description after NFC normalization, line-ending normalization and whitespace collapse. Inferred needs require a separate inference label and excerpt. These checks cannot establish truth, meaning, negation or completeness. Review the original posting and evidence. The line-oriented mock may miss unlabeled requirements and rejects lines longer than 480 characters. Detailed evidence in the private database can be sensitive.

### Prefilter and rubric fit-1

Exclude an exact current-employer match when configured or a confirmed annual CAD base maximum strictly below the private target. Exclusions have no score or agent run. For imported metadata, use `salary_period: "annual_base"` only when the employer explicitly identifies annual base pay. The other recognized labels are `annual base`, `base salary per year` and `base annuelle`. An ordinary annual period also requires a clearly labelled base-pay line with matching minimum and maximum. Unlabelled amounts, bonus or total compensation, foreign currencies and hourly figures are never converted to a guaranteed annual base.

| Dimension | Weight | Mock or deterministic anchors |
|---|---:|---|
| Technical | 25% | Floor of the mean across recognized skill matches. Direct 100, transferable 70, unconfirmed 50, explicit gap 0 |
| Experience | 20% | Relevant professional skill signal 90, internship 70, otherwise 50. No duration inferred |
| Compensation | 20% | Confirmed minimum at target or higher 100, overlap or unknown 50. Overlap needs clarification |
| Stability | 15% | Preferred type 100, other known type 60, disfavoured contract 25, unknown 50. Full time alone is unknown |
| Growth | 10% | Recognized mentoring or training-budget signal 80, otherwise 50 |
| Location | 5% | Recognized region 100, otherwise 50. Remote access from Québec is never assumed |
| Language | 5% | Supported reported locale 100, unknown 50. This does not verify required fluency |

The weighted sum divided by 100 yields a heuristic score. From 80 the band is high priority, from 65 manual review, from 50 low priority and below 50 archive. A confirmed unmet mandatory requirement blocks. Unconfirmed mandatory requirements, material review flags, source conflicts and eligibility uncertainties prevent automatic high priority. Missing salary alone stays neutral. Age, clearance, work authorization and professional registration always require human verification. No score changes application state or predicts hiring probability.

### Persistence and benchmarking

Migration 0004 extends `evaluations` with nullable provenance fields and a unique identity for validated or excluded results. The identity hashes mock mode, job ID and content, selected facts and profile version, relevant preferences, filter results, prompt, model configuration, output contract, weights and rubric version. For compatibility the original `candidate_hash` is a combined context hash. Separate `fact_hash` and `preference_hash` preserve the components. Observation times do not affect identity. Failures retain a run link and no reusable key. A rubric change currently reruns the mock to keep a single validation path. Replaying unchanged input performs no new model call. There is no guarantee against simultaneous duplicate computation before the unique insert.

[Benchmark fixtures](tests/evaluation/fixtures/benchmark.json) include 15 synthetic cases in French, English and both languages. Each includes expected interpretation, required posting evidence and unacceptable claims. For a separately approved production benchmark, run only these fixtures with synthetic facts. Compare requirement recall, evidence validity, false eligibility claims, bilingual consistency, deterministic score agreement, latency and usage cost. Review qualitative meaning rather than exact phrasing. Do not run a live benchmark without separate authorization.

## Phase 3B-live | Synthetic benchmark preparation

Run from the repository root in PowerShell. Keep provider settings empty and paid AI disabled. The first command after setting the interpreter installs the locked dependencies. Skip it in an already provisioned environment.

```powershell
$python = ".\.venv\Scripts\python.exe"
& $python -m pip install -r requirements.lock
& $python -m app.evaluation.benchmark --provider openai --model gpt-6-luna --stage smoke --fixture bilingual --fixture injection --fixture geo --dry-run
```

The smoke plan prints the fixture IDs and zero actual spend. Dry-run is the default. These optional plans preview the full set and an illustrative comparison subset. Choose comparison cases only after identifying specific weaknesses.

```powershell
& $python -m app.evaluation.benchmark --provider openai --model gpt-6-luna --stage full --dry-run
& $python -m app.evaluation.benchmark --provider openai --model gpt-6.2-sol --stage comparison --fixture alternative --fixture long_fr --dry-run
```

To exercise the local simulation explicitly, use `& $python -m app.evaluation.benchmark --provider mock --stage smoke --run`. It reads the fixed synthetic fixtures, migrates a temporary SQLite database and prints JSON. Exit 0 indicates successful planning or passing automated checks, 1 indicates failed checks and 2 indicates a blocked run or invalid configuration. Mock token counts and CAD estimates are simulated. The report leaves human review pending and never recommends production use.

**Deferred while billing is unresolved. Preserve the outstanding reservation and do not retry.** For future reference only, after reconciliation and fresh explicit approval, set `OPENAI_API_KEY` locally in ignored `.env`, confirm Standard USD pricing without regional premiums and use the existing migrated database at `data/jobsearch.sqlite3`. Keep `ENABLE_PAID_AI=false`. The temporary switch and explicit approval flag apply only to three pinned synthetic payloads. Rates expire after 2026-12-25 UTC. The proposed smoke limit is CAD 0.40 within CAD 2 total. The ledger reserves CAD 0.383115 before each request, settles reported usage and blocks repeats or outstanding holds.

```powershell
$env:ENABLE_OPENAI_SMOKE = "true"
try {
    & $python -m app.evaluation.benchmark --provider openai --model gpt-6-luna --stage smoke --run --approve-smoke
} finally {
    Remove-Item Env:ENABLE_OPENAI_SMOKE
}
```

The [decision record](docs/phase-3a-openai-v1.md) covers the proposed CAD 2 combined limit, per-stage approvals, privacy, accounting prerequisites and human review. No live stage is approved.

## Phase 3C | Local simulated application drafts

Use an imported job ID with the configured candidate files and revision 0004 or later. From PowerShell

```powershell
$python = ".\.venv\Scripts\python.exe"
& $python -m app.documents generate --job-id 1
$package = & $python -m app.documents show --job-id 1 | ConvertFrom-Json
if ($LASTEXITCODE -eq 0) { Invoke-Item -LiteralPath $package.folder }
```

Generation reuses or refreshes the mock evaluation. Excluded, blocked or unvalidated jobs produce no new drafts. Each version in Git-ignored `output/applications/` contains editable UTF-8 exports `resume.txt`, `letter-fr-CA.txt` and `letter-en-CA.txt`. French is primary except for English-only postings. The résumé preserves selected candidate statements in their original language. Review the wording and translate where needed.

`show` locates the last saved package without reevaluating. It flags files edited since generation. Run `generate` to check for changed inputs. Unchanged inputs preserve edits. New versions leave older files intact. Check the original job link, flags and fact IDs in `package.json`. Every version requires human review, including edits. Recheck claims and the 159-word letter body limit after editing. Nothing is sent.
