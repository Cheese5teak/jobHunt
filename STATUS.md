# Status — MVP Batch 3A ready for candidate review

## Gmail 204 fix · 2026-12-22

- Retry message-list HTTP 204 once with an expanded field selection. Repeated first-page 204 shows unconfirmed counts and preserves the checkpoint. Profile, message and pagination failures remain errors. Restart and retry Preview counts. No live mailbox access.
- `& $python -m pytest -q tests/discovery/test_alerts.py --tb=short` passed 30. `& $python -m pytest -q --tb=short` passed 265. Discovery JavaScript syntax check passed.

## Discovery yield and local practice · 2026-12-22

- Added bilingual Gmail ID-only previews, temporary filters, sync diagnostics and incomplete excerpt handling. Real mailbox yield is still unknown. Run **Discovery → Filters and diagnostics → Preview counts** before syncing. The expanded subject filter starts a fresh checkpoint with processed-ID deduplication.
- Added queue-based offline Edge practice with confirmed private answers, optional PDF attachment, reviewed letters, interruption recovery and separate manual submission tracking. See [setup and walkthrough](README.md#batch-3a--discovery-diagnostics-and-local-application-practice). Install with `& $python -m pip install -r requirements-browser.lock`. No new migration, `& $python -m alembic heads` returned 0006.
- With `$python = ".\.venv\Scripts\python.exe"`, `& $python -m pytest -q tests/discovery/test_alerts.py tests/evaluation/test_assistance.py tests/evaluation/test_preparation.py --tb=short` passed 46. Full `& $python -m pytest -q --tb=short` passed 260 in 135.48s including headless Edge. Node syntax checks and pip check passed.
- Await candidate review. No live Gmail or employer access, paid AI, outbound messages, submissions or scheduling. The OpenAI reservation remains untouched.

## Preparation queue · 2026-12-22

- Added [mock batch preparation](README.md#batch-2--preparation-queue), priority and evidence checks, private FR/EN PDF registration, bilingual review controls and resumable application results. Migration 0006 adds one nullable JSON column. Stop the server, back up SQLite, run `& $python -m alembic upgrade head`, then restart. Development data and the OpenAI reservation were untouched.
- With `$python = ".\.venv\Scripts\python.exe"`, `& $python -m pytest -q tests/evaluation/test_preparation.py tests/evaluation/test_dashboard.py tests/evaluation/test_documents.py tests/test_database.py --tb=short` passed 25 tests. `& $python -m pytest -q --tb=short` passed 242 in 51.30 seconds. Node syntax checks passed. No live Gmail or AI calls, browser automation, email or submission.
- Read-only local counts before migration showed zero processed messages, leads and Gmail postings, with no error in the last report. Real alert quality remains unknown. Review the Gmail filters, register PDFs and verify relevant facts. Next proposed batch after approval — validate discovery yield with redacted samples and refine review.

## Historical milestone records

## Gmail and alert discovery · 2026-12-21

- Added optional read-only desktop OAuth, filtered incremental Gmail sync, LinkedIn/Indeed/Glassdoor alert parsing and bilingual Discovery controls. Incomplete leads stay separate until manual completion or permitted JSON or JSON-LD enrichment. Complete listings use normal discovery. No automatic evaluation, email, submission, live AI or Batch 2 work. Existing OpenAI hold untouched.
- [Setup and usage](README.md#batch-1--optional-gmail-alert-discovery) require upgrading to additive revision 0005 and restarting the server. Only temporary databases were migrated. Gmail defaults off. Configure an ignored desktop client, labels/query and local consent. Enrichment needs exact authorized endpoint mappings. No live account or employer access tested. Template variations may need manual completion.
- With `$python = ".\.venv\Scripts\python.exe"`, `& $python -m pytest -q tests/discovery/test_alerts.py tests/discovery/test_http.py tests/evaluation/test_dashboard.py --tb=short` passed 37 tests including 100 synthetic postings. Updated the exact schema expectation for three new tables. The migration test passed and `& $python -m pytest -q --tb=short` passed all 228 in 71.84 seconds. Edge verified FR/EN lead review and manual completion offline.

## Local dashboard · 2026-12-20

- Added the [FR/EN dashboard](README.md#browser-dashboard) at `/` with manual import, search, filters, details, mock evaluation, text draft editing and downloads, statistics and manual tracking. Existing revision 0004 tables store next actions, dates, version-specific approval and event history. No migrations or dependencies added.
- Live AI and discovery remain disabled. No paid calls or changes to the outstanding reservation. No automatic submissions.
- With `$python = ".\.venv\Scripts\python.exe"`, `& $python -m pytest -q tests/evaluation/test_dashboard.py tests/test_foundation.py --tb=short` passed 28 tests. `& $python -m pytest -q --tb=short` passed all 214 in 38.52 seconds. Node syntax check passed. Edge verified import, evaluation, generation, editing, language switching, search and tracking with a temporary synthetic database on port 18671.
- Restart the existing server with Ctrl+C and `& $python -m app.main` before opening http://127.0.0.1:8000/. Automatic approval review blocked replacing the old process. Its health check passes but it still returns 404 at the root. API docs remain disabled.

## Phase 3C · 2026-12-20

The candidate reported a failed OpenAI smoke test and unavailable credits. **Defer live AI, preserve the outstanding reservation and do not retry.** No live requests, discovery, submissions, dependencies or migrations in this phase.

- [Application CLI](README.md#phase-3c--local-simulated-application-drafts) uses the existing mock evaluation, AIService and MockProvider. Run `& $python -m app.documents generate --job-id 1` or `& $python -m app.documents show --job-id 1` with an imported ID. Editable UTF-8 résumé and two letters, fact references and review flags stay under ignored `output/applications/`. Unchanged inputs preserve edits. Human review is always required.
- With `$python = ".\.venv\Scripts\python.exe"`, `& $python -m pytest -q tests/evaluation/test_documents.py --tb=short` passed 7 tests including synthetic hold preservation. `& $python -m pytest -q --tb=short` passed 211 in 27.83 seconds.
- Next, review the simulated drafts. Résumé statements retain source language. Verify claims, eligibility flags and edited word counts manually.

## MVP smoke preparation · 2026-12-20

The candidate accepted the 198-test offline adapter at revision 0004. No paid call was made. Lever and general paid AI remain disabled.

- Prepared three pinned Luna requests for bilingual, injection and geo. The existing ledger enforces one attempt each, outstanding holds, CAD 0.40 smoke and CAD 2 combined across months within the monthly cap. The full-context reservation of CAD 0.383115 required increasing the proposed smoke share from CAD 0.25.
- [Rates and privacy](docs/phase-3a-openai-v1.md) checked 2026-12-20. CAD 1.4426 per USD dated 2026-12-18. Refresh after 2026-12-25 UTC. Account access and actual billing remain unverified.
- With `$python = ".\.venv\Scripts\python.exe"`, `& $python -m pytest -q tests/evaluation/test_benchmark.py tests/ai/test_openai.py --tb=short` passed 45 tests. `& $python -m pytest -q --tb=short` passed all 204 in 36.63 seconds. Alembic current remains 0004 (head). Smoke dry-run confirmed three IDs and zero spend.
- Superseded by the reported smoke failure and billing hold above.

## Phase 3B-live · 2026-12-20

The candidate approved Phase 3B after verification of 159 passing tests and revision 0004. Approval covers offline adapter preparation, Responses with strict JSON Schema, disabled storage, no tools, zero SDK retries and the dependency changes below. The offline adapter was subsequently accepted. No paid execution, real benchmark, live discovery or Phase 3C work occurred.

- Added the OpenAI adapter behind the central AI service. Each attempt requires a reservation. The existing ledger separates simulated and production spending. Mock HTTP tests cover the Posting Decoder, refusal, incomplete and invalid output, deadlines, rate limits, model identity, usage, reconciliation and redaction.
- Pinned openai 3.74.1, jiter 0.21.0 and sniffio 1.3.1. All were already installed. No clean installation was tested.
- Added an isolated benchmark CLI with dry-run plans and explicit mock execution. Extended the fixture set to 15 with expected evidence and fact references. Revised the simulated decoder and narrowed a geographic rule that incorrectly flagged language alternatives. Tests use synthetic facts and disposable databases.
- [Decision record](docs/phase-3a-openai-v1.md) and [PowerShell plans](README.md#phase-3b-live--synthetic-benchmark-preparation) describe the model comparison and stage gates.

### Offline verification

From the repository root with `$python = ".\.venv\Scripts\python.exe"` in PowerShell

- `& $python -m pytest -q` passed all 198 tests in 34.47 seconds.
- `& $python -m alembic current` and `& $python -m alembic heads` both reported `0004 (head)`. No new migration.
- `& $python -m pip check` found no broken requirements. `& $python -m pip install --disable-pip-version-check --no-index --dry-run -r requirements.lock` exited 0.
- `& $python -m app.evaluation.benchmark --provider openai --model gpt-6-luna --stage smoke --dry-run` selected bilingual, injection and geo. Spend was CAD 0.

### Pending decisions

Review the offline implementation first. No production model qualifies yet. Account access, exact wire behavior, token bounds, privacy, dated pricing and CAD conversion remain unverified or unapproved. Before enabling any paid stage, enforce its cumulative allowance against a persistent shared ledger and restrict inputs to approved synthetic fixtures. The proposed CAD 2 total within the CAD 50 monthly ceiling requires fresh approval for each stage. Semantic review and zero critical failures are required. Keep paid AI and Lever disabled.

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

The candidate subsequently approved this milestone and offline adapter preparation. See the current review gate above.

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
