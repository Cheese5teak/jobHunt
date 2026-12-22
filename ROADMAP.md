# Milestones

Complete one phase, run tests, update STATUS.md and get approval before proceeding.

## MVP batches

- Batch 1 added optional read-only Gmail discovery, incomplete leads and permission-controlled enrichment.
- Batch 2 connects complete imports to mock evaluation, PDF CV selection, bilingual drafting and the preparation queue. Resume pending jobs and retry isolated failures on demand. No new submission, messaging or scheduling capabilities.
- **Batch 3A · candidate review** adds Gmail count previews, parsing diagnostics, excerpt handling and isolated application practice with confirmed answers. No live form integration. Verify real discovery yield in the dashboard and review the local workflow before further work.

## 1 — Foundation
- Inspect existing project and preserve user files; initialize if needed.
- Create Python package app/, settings module, FastAPI GET /health (no secrets, JSON status).
- Add SQLAlchemy SQLite setup and Alembic initial migration for jobs, companies, evaluations, applications/events; use local private data directory and enable foreign keys.
- Define Pydantic schemas for candidate preferences/profile and initial job record; load from private configurable files, reject malformed values and do not log contents.
- Add pytest tests using temporary databases and synthetic candidate fixtures: health, config, migration, constraints, no network calls; verify Git ignore rules.
- Document PowerShell startup/migrations/tests in README; record implementation status.
- Acceptance: reproducible local setup, tests passing, health endpoint, database migration, validated configuration; zero external calls.

## 2 — Discovery
- Manual JSON/text import, source adapter interface, normalize, dedup, source provenance.
- Implement authorized public listing adapters one at a time, with fixtures/mocked HTTP, timeouts, pagination, rate limit and capped retries.
- Acceptance: idempotent ingestion; duplicate and malformed inputs handled, original links retained, no external write.

## 3 — AI and document generation
- Introduce provider abstraction, prompt loading, schemas, deterministic scoring, budget ledger.
- Implement posting decoder, resume tailor and bilingual letter engine, fact validation; begin dry runs with synthetic fixtures.
- Acceptance: single job → evaluated → two reviewed letter drafts, with correct provenance, schema validation, fallbacks and budget caps. No invented facts or external actions.

## 4 — Local review UI
- Job list/filter, posting/analysis pane, document edit/preview, versioned approval, export DOCX and original application URL.
- Acceptance: edit invalidates approval; applicant submits manually; no external side effects.

## 5 — Tracking and scheduled runs
- Application event history, manual submission confirmation, CSV export, reminders, metrics, optional permitted email alert imports.
- Schedule locally with Windows Task Scheduler; set run locks, idempotence, limits, retries and failure recovery.
- Acceptance: scheduled pipeline dry-run, durable state, accurate metrics and no uncontrolled calls.

## 6 — On-demand modules
- Career strategist, warm outreach drafts, interview simulator, salary advisor. Add only after the MVP works; use the dedicated prompts and validated contracts.
- Acceptance: grounded outputs, approval gates, no outbound automation. Evaluate whether permitted assisted form filling is worthwhile as a separately approved enhancement.
