# JobSearchAgent

Phase 3B adds mock-only posting evaluation and deterministic scoring alongside offline SQLite job import. The discovery CLI runs without candidate files, API keys or a running server. FastAPI still validates private candidate files on startup. Live discovery, production AI and submissions are disabled.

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

Expect revision `0004 (head)` after upgrading. Startup validates both candidate files without logging their contents. In another PowerShell window, run `Invoke-RestMethod http://127.0.0.1:8000/health`. The JSON response is `{"status":"ok"}`. This checks process liveness only. Use Ctrl+C to stop the server.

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

Lever is selected for permission review only. The HTTP layer only accepts mocked transports. Before enabling a provider, record official documentation and terms URLs, review date, endpoint, intended use, explicit permission, authentication, tenant limits, pagination, rate limits, attribution, storage and redistribution rules, access restrictions, proposed implementation and unanswered questions. Present the record for candidate approval. Obtain separate approval for any live smoke test.

## Phase 3A offline AI infrastructure

No paid or live model path exists. Keep `ENABLE_PAID_AI=false`. No API key or OpenAI SDK is required. The FastAPI startup checks are unchanged. Discovery accepts revisions 0002 through 0004. AI audit records require at least 0003. Evaluation persistence requires 0004. Run the upgrade in the setup section before using the service.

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

[Benchmark fixtures](tests/evaluation/fixtures/benchmark.json) include 12 synthetic cases in French, English and both languages. Each includes expected interpretation, required posting evidence and unacceptable claims. For a separately approved production benchmark, run only these fixtures with synthetic facts. Compare requirement recall, evidence validity, false eligibility claims, bilingual consistency, deterministic score agreement, latency and usage cost. Review qualitative meaning rather than exact phrasing. Do not run a live benchmark without separate authorization.
