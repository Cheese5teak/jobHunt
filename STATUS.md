# Status — Phase 3B mock Posting Decoder ready for review

## Phase 3B · 2026-12-20

The candidate approved Phase 3A and the Phase 3B implementation brief. This milestone implements only offline simulated evaluation. No production AI, paid call, live Lever discovery, application transition, résumé, letter, outreach or Phase 3C work occurred.

### Implementation

- `app/evaluation/prefilter.py` checks the configured employer exclusion, annual CAD base target, work arrangements, location, employment, posting locale, seniority and review signals before provider use. Exclusions record reasons with no score and no provider call. Unknowns and eligibility remain visible for review.
- `app/agents/posting_decoder.py` builds a deterministic simulation using the existing Phase 3A mock contract, task service, prompt loader and spending ledger. `app/evaluation/schemas.py` and `evidence.py` bound context and require typed evidence. Private candidate JSON and prompts were left unchanged. Optional profile fields allow a current employer and typed, dated facts. If the employer is absent from structured configuration, verify it manually.
- `scoring.py` implements fit-1 with weights of 25/20/20/15/10/5/5 for technical fit, relevant experience, compensation, stability, growth, location and language. Unknown dimensions start at 50. Bands start at 50, 65 and 80. Mandatory blockers override the score. Review flags prevent high priority. See [README](README.md#prefilter-and-rubric-fit-1) for anchors, assumptions and evidence rules.
- `repository.py`, `service.py` and `cli.py` support evaluate, prefilter-only dry-run, show and list. Alembic 0004 extends the existing evaluations table. The unique identity covers mock mode, job content, context, preferences, prompt, model, schema and rubric inputs. History is preserved. Unchanged observations reuse prior validated simulations. Failed attempts are never reused. Rubric changes rerun the mock. Discovery remains compatible with 0002–0004.

### Verification and limitations

- On Windows with the existing Python 3.11.9 environment, `$python = ".\.venv\Scripts\python.exe"`, `& $python -m pytest -q` passed **115 baseline tests before editing** in 11.26 seconds. `& $python -m alembic current` reported 0003.
- After implementation, `& $python -m pytest tests/evaluation -q --tb=short --maxfail=4` passed **44 evaluation tests** in 6.29 seconds. This includes an upgrade with populated 0003 jobs, observations, application, agent run and prior evaluation, followed by replay, foreign-key and history checks. The socket guard remained active.
- The combined post-change command outside the sandbox was declined. The sandbox cannot launch the Store Python 3.11 executable. The candidate chose separate test results and sandboxed checks. There is no combined post-change regression result. The development database remains at **0003**. Upgrade it before using the new evaluation commands. Only disposable databases were migrated.
- Ran the [PowerShell demo](README.md#repeatable-demo) on an isolated database with synthetic configuration. Verified a bilingual import, dry-run, persisted evaluation, unchanged replay with the original run ID, changed posting, reevaluation, show and list. Read-only inspection confirmed one job, two runs, two evaluations, zero applications and no foreign-key errors. A subsequent adjustment distinguished an explicit junior title from missing seniority in the automated tests.
- Sandboxed Python 3.13.5 with the virtual environment's site-packages on PYTHONPATH and `-S` ran `-m pip check` with no broken requirements, `-m pip install --disable-pip-version-check --no-index --dry-run -r requirements.lock` with exit 0, and `-m alembic heads` reporting 0004. All 29 pinned versions matched installed metadata. Python 3.11 syntax checks passed. No dependency change. Checked private paths with `git check-ignore`, inspected `git status --short -uall` and ran `git diff --check`. No staging or commits.

### Review stop

Simulation scores must stay outside real-world recommendations and analytics. The mock uses a small bilingual vocabulary and line-based signals. Fact IDs and literal excerpts prove provenance only. They cannot guarantee semantics, coverage, skill depth, eligibility, geography or employer intent. Missing dates and unconfirmed qualifications require human review. A more complete benchmark proposal and [12 synthetic fixtures](tests/evaluation/fixtures/benchmark.json) cover bilingual evidence, unsupported claims, restrictions and instruction injection. No live benchmark was run.

Request candidate review of Phase 3B before any Phase 3C work. Production client, SDK, model, price, currency conversion, paid tests and live Lever access remain separately unapproved.

## Approved Phase 3A offline AI infrastructure

## Phase 3A · 2026-12-20

The candidate approved the completed Phase 3A milestone. The approved Phase 1 foundation and Phase 2 offline discovery remain in place. Lever stays disabled and its permission inquiry remains unsent. No model API was called. No specialized agent, scoring, document generation, outreach or submission was implemented.

### Delivered

- `app/ai/provider.py`, `schemas.py`, `errors.py` and `mock_provider.py` define the provider interface, structured contracts, typed failures and deterministic fixtures. `service.py` accepts mock execution only. Paid settings and billable providers are rejected.
- `prompts.py` allowlists all eight agent IDs and composes their unchanged UTF-8 prompts with the shared system file. Untrusted data travels separately. Strict Pydantic validation rejects unexpected fields and incomplete results.
- `pricing.py`, `budget.py` and `repository.py` implement per-agent model selection, versioned decimal pricing, dated currency conversion, conservative per-attempt reservation and reconciliation. The operational cap is at most CAD 50 per UTC month, subject to lower local settings. Unknown usage keeps a hold. Each retry requires independent funds. All prices used in tests are synthetic.
- `cache.py` keeps only opted-in, validated outputs in bounded process memory. Fingerprints cover the request context, instructions hash, model configuration, input and schema. No response bodies or prompts are stored in the ledger. Hits create zero-cost metadata and preserve original charges.
- Alembic `0003` adds only `agent_runs`. Discovery accepts 0002 and 0003. Earlier migrations, prompt files, dependencies, lockfile and private candidate records are unchanged. See [README](README.md) for the offline workflow.

### Verification on Windows with Python 3.11.9

From the repository root using `$python = ".\.venv\Scripts\python.exe"` in PowerShell.

- Baseline `& $python -m pytest -q` passed 73 tests at 0002. The first expanded run exposed duplicate exchange-rate arguments in a test fixture. Corrected the fixture. Final `& $python -m pytest -q` passed **115 tests in 18.73 seconds**. Coverage includes invalid and refused replies, UTF-8 prompts and traversal, model and context changes, secret redaction, rollback, simultaneous reservations, exact limits, UTC rollover, cache writes and retained unknown usage. The existing network guard stayed enabled.
- Verified `& $python -m alembic upgrade 0002`, `& $python -m alembic upgrade head` and `& $python -m alembic current` on a separate SQLite file. A populated temporary 0002 upgrade preserved discovery jobs, keys and observations. After an integrity-checked backup at `data/before-0003-3b161d19c80e43bd830983410b880665.sqlite3`, the development database was upgraded. Both `& $python -m alembic current` and `& $python -m alembic heads` reported `0003 (head)`. No development database downgrade.
- `& $python -m pip check` found no broken requirements. `& $python -m pip install --disable-pip-version-check --no-index --dry-run -r requirements.lock` exited 0. A clean installation was not attempted. No SDK dependency added.
- `git check-ignore candidate/profile.json candidate/preferences.json .env data/jobsearch.sqlite3 data/imports/posting.txt` matched every private path. Reviewed `git status --short -uall` and `git diff --check`. No staging or commits.

### Limits and decisions

The [OpenAI decision record](docs/phase-3a-openai-v1.md) documents the proposed Responses API, Python SDK 3.74.1, model options and official pricing, privacy and retry sources. SDK adoption, model, rates, FX policy, production adapter and any paid request remain unapproved. No API key is needed. Production must independently bound token usage, enforce transport timeouts, account for provider billing categories and separate real spending from simulations.

Local reservations cannot guarantee provider billing limits. Interrupted and unknown charges need manual review. There is no provider reconciliation API or automatic expiry. Cache reuse is per service instance. Never supply secrets or complete profiles. Synthetic tests do not measure model quality, live latency or actual billing.

Phase 3A review completed. Live discovery and paid AI require separate decisions.

## Phase 2B | Lever selected for permission review

## Provider review · 2026-12-20

[Provider research v1.0](docs/phase-2b-provider-research-v1.md) compares Greenhouse, Lever and Ashby against the permission prerequisite and weighted criteria. It includes official links, all 19 requested employers, two additional Montréal examples, implementation gaps and a conditional one-provider plan.

**No provider is cleared for live ingestion.** The candidate selected Lever on 2026-12-20. No employer board has been selected. Its documentation addresses third-party retrieval of published jobs. Confirm employer-specific authorization, request limits and local retention of complete posting histories before proceeding. Workleap linked to Greenhouse, the only confirmed match among the named employers. Mistplay linked to Lever outside the scored sample. No vacancies were verified.

No production transport, adapter, migration or configuration change was made. No provider collection requests or external writes occurred. Lever implementation and a live smoke test require separate approvals.

Research regression check on 2026-12-20 — `.\.venv\Scripts\python.exe -m pytest -q` passed all 73 offline tests in 19.51 seconds. The CAE careers entry and National Bank's linked portal were unavailable through the research tool. Unknown platform assignments remain unscored.

## Approved offline Phase 2 foundation

The candidate approved the completed Phase 2 offline discovery foundation on 2026-12-20. Phase 1 remains approved. Verification on Windows with Python 3.11.9 included 73 passing tests and Alembic revision `0002 (head)`. No AI calls, outreach or submissions occurred.

## Implementation

- `app/discovery/manual.py` and `schemas.py` read bounded UTF-8 JSON objects, arrays and plain text with separate metadata. The discovery CLI does not call the candidate loader or retrieve supplied links. `app/settings.py` adds file size and batch limits.
- `normalization.py` and `identity.py` implement version 1 normalization, conservative URL comparison, SHA-256 content hashing and separate similarity fingerprints. Raw Unicode, URLs, descriptions, languages and source dates remain in private observations. Locale comes only from recognized reported values. Working hours, permanence and work arrangement stay separate. No salary conversions.
- `repository.py` uses the existing SQLAlchemy engine and validates JobRecord after company resolution. `app/schemas.py` now accepts calendar dates and fractional job salaries. `service.py` isolates posting transactions and rolls back dry-run batches. `reporting.py` and `cli.py` return safe JSON results, zero-based indices and advisory duplicate flags. See README for exit codes.
- `base.py` defines the synchronous source contract, configuration, pages and diagnostics. `http_client.py` only accepts HTTPX2 mock transports. It restricts GET to the configured HTTPS host, rejects redirects, limits response bytes and applies pacing, timeouts, retry limits and Retry-After. Service limits cover pages, records, repeated cursors and the source deadline.

## Storage and decisions

Alembic `0002` extends `0001` without replacing jobs or applications. The original migration is unchanged. Added job columns for reported updates, salary period, arrangement, hours and internal modification time. Source dates retain ISO precision. Internal observations use UTC.

- `job_keys` uniquely maps canonical URLs (reserved empty namespace) and source/external ID pairs to jobs. Importers must supply tenant-qualified namespaces for board-local IDs. The first source remains primary. Original links, aliases and distinct snapshots are recoverable through `job_observations`. Replaying an identical snapshot advances last seen monotonically.
- Conflicting keys and ambiguous company matches require review. Company lookup uses exact normalized names. Fingerprint matches alone remain separate with an advisory. An external ID alone cannot move an unrelated employer's posting to a new URL.
- Changed primary-source content updates the same ID. With no revision evidence, primary-source import order governs. Older revisions, conflicting content at the same modification time, incomparable timestamps and conflicting secondary sources retain evidence and report revision conflicts. Absence from a page never closes a job.
- The original salary constraint requires currency. Unlabelled numeric amounts remain in raw evidence only. Unknown values are never inferred. No candidate configuration files were changed.

## Verification

Commands ran from the repository root with `$python = ".\.venv\Scripts\python.exe"` in PowerShell.

- `& $python -m pytest -q` passed 26 baseline tests and 73 final tests in 5.97 seconds on the final run. New tests in `tests/discovery/` use temporary databases, synthetic records, mock transports and simulated time. Existing database and ignore assertions now cover the new tables and import paths.
- Fresh upgrades, replay, populated `0001` upgrade, application references, foreign keys and disposable downgrades passed. `& $python -m alembic heads` returned `0002 (head)`. Verified `& $python -m alembic upgrade head` and `& $python -m alembic current` on a disposable database before upgrading the local development database. Both reached `0002 (head)`. The integrity-checked pre-upgrade backup is `data/before-0002-bfae83ffeb4a4b6cb758f6e9cbc43036.sqlite3`. No downgrade or reset of the development database.
- The disposable CLI smoke test exercised help, JSON dry-run, creation, unchanged replay, changed content update, text replay with metadata and listing. One job remained. A fresh Uvicorn instance on an ephemeral loopback port returned HTTP 200 and `{"status":"ok"}` for GET /health and was stopped.
- `& $python -m pip check` found no broken requirements. `& $python -m pip install --disable-pip-version-check --no-index --dry-run -r requirements.lock` exited 0. No dependencies or pins changed. Only comments changed in requirements.txt. No fresh installation was attempted.
- `git check-ignore candidate/profile.json candidate/preferences.json .env data/jobsearch.sqlite3 data/imports/postings.json data/imports/body.txt` matched all paths. Reviewed `git status --short -uall`. The scaffold and project files were untracked at that milestone. Nothing was staged or committed.

## Reproducing the checks and known limitations

Run the disposable PowerShell example in README. Set `$env:DATABASE_URL = "sqlite:///./data/imports/review.sqlite3"` in a fresh shell for a separate review database, migrate it, then use `& $python -m app.discovery.cli --help`. Verify dry-run leaves no rows, replay preserves one ID, and changed text updates it. Close that shell to discard the override. Check health separately with `& $python -m app.main` and `Invoke-RestMethod http://127.0.0.1:8000/health`.

- The company lookup scans names and may need indexing for larger volumes. Source observations accumulate with distinct snapshots. There is no automated conflict resolution. Keep imported files under ignored data/imports or outside Git.
- HTTP behavior was verified only with generic fixtures. Deadline checks occur between operations and cannot interrupt an arbitrary blocking adapter. The offline milestone did not test live endpoints or provider mappings. See the Phase 2B research above for the subsequent terms review. No external collection occurred.
- Before adding one provider, obtain candidate selection, prepare the official documentation and permissions record described in README, and present it for approval. A live smoke test requires separate approval. Keep uncertain sources disabled.

## Outstanding Lever decision

Review the [unsent Lever permission request](docs/lever-permission-request.md). Sending requires approval of the specific message and recipient. Record applicable provider and employer conditions before implementation. Live integration stays disabled.

## Phase 1 candidate approval

The candidate approved Phase 1 after independently running both checks in PowerShell.

- `.\.venv\Scripts\python.exe -m pytest -q` — 26 passed in 0.83 seconds.
- `.\.venv\Scripts\python.exe -m app.main` — startup completed on `127.0.0.1:8000`. A live `GET /health` returned HTTP 200.

## Phase 1 record

### Completed
- Added local settings, strict candidate and job schemas, private JSON validation at startup and FastAPI GET /health. Private files were left unchanged.
- Applied Alembic 0001 to the ignored local SQLite database. SQLAlchemy enables foreign keys per connection. The migration covers companies, jobs, evaluations, applications and application events.
- Added synthetic offline tests, pinned dependencies and PowerShell setup instructions. No discovery, paid calls, external requests or submission logic were added.

### Verification
Ran from the project root using .venv\Scripts\python.exe on Windows.
- `python -m pytest -q` passed all 26 tests. The first run had two failures because Windows asyncio uses loopback for socket pairs. The corrected guard allows numeric loopback and blocks external connects and DNS. Tests cover health, privacy, malformed settings and records, migration replay and rollback, constraints and Git exclusions.
- `python -m alembic upgrade head` succeeded and `python -m alembic current` reported `0001 (head)`.
- `python -m pip check` found no broken requirements. Checked the lock offline using `python -m pip install --disable-pip-version-check --no-index --dry-run -r requirements.lock` and verified all direct and transitive versions against installed package metadata.
- Separately ran `load_candidate(Settings())` locally to confirm compatibility without displaying contents. Automated tests use only synthetic fixtures.
- `git check-ignore candidate/profile.json candidate/preferences.json .env data/jobsearch.sqlite3` matched all four paths. Reviewed `git status --short -uall`. No staging or commits.

### Decisions and limitations
- Health reports liveness only. Verify database revision separately. Startup requires both private files. Custom private paths need their own Git exclusions if placed outside ignored directories.
- Used the existing environment for offline verification. A clean install from a package index was not exercised. The lock omits the unused provider SDK. HTTPX2 supports the installed Starlette in-process test client.
- Canonical URL and source plus external ID enforce uniqueness. Fingerprints are indexed without enforcing uniqueness because distinct jobs may share one.

### Deferred decisions

Confirm the exact SQL dialect, measurable results, entitlement to professional titles, commute preferences, optional compensation details, contact information and job-specific eligibility with the candidate before relevant use. Model and pricing selection remains in Phase 3. These decisions do not block discovery planning.
