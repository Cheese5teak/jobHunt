# JobSearchAgent

Phase 2 supports offline job import into SQLite. The discovery CLI runs without candidate files, API keys or a running server. FastAPI still validates private candidate files on startup. Live providers, AI calls and submissions are disabled.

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

Expect revision `0002 (head)`. Startup validates both candidate files without logging their contents. In another PowerShell window, run `Invoke-RestMethod http://127.0.0.1:8000/health`. The JSON response is `{"status":"ok"}`. This checks process liveness only. Use Ctrl+C to stop the server.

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

No provider is selected. The HTTP layer only accepts mocked transports. Before enabling a provider, record official documentation and terms URLs, review date, endpoint, intended use, explicit permission, authentication, tenant limits, pagination, rate limits, attribution, storage and redistribution rules, access restrictions, proposed implementation and unanswered questions. Present the record for candidate approval. Obtain separate approval for any live smoke test.
