# JobSearchAgent — project specification

## Goal
A low-cost, local-first French-first bilingual job-search assistant for selective early-career software opportunities in Greater Montréal. Discover permitted listings, qualify them against candidate preferences and factual experience, generate reviewable application packages, and track outcomes. The candidate retains control of submissions, communications and eligibility declarations.

## Architecture
Python 3.11+, FastAPI, SQLAlchemy 2, SQLite + Alembic, Pydantic, OpenAI API behind a provider adapter, HTTPX, Jinja2/HTMX dashboard (later), python-docx (later). Windows Task Scheduler (later). Avoid distributed agent frameworks, cloud hosting, vector stores and extra services until justified. Separate coding assistant (Codex) from runtime AI calls.

```mermaid
flowchart TD
  A[Permitted job sources and manual imports] --> B[Normalize and deduplicate]
  B --> C[Deterministic filters]
  C --> D[Posting decoder]
  D --> E[Score and prioritize]
  E --> F[Resume tailor and bilingual cover letters]
  F --> G[Claim validation and local review queue]
  G --> H[Candidate exports and submits manually]
  H --> I[Application tracker and weekly review]
  I --> C
```

The orchestrator owns execution order, limits, retries and state. AI agents are functions with JSON request/response contracts, not independent actors. Save stage results and rerun only changed inputs. Use stable IDs, unique constraints, content hashes and transactional writes. A failed evaluation must not produce an approved application.

## Module contracts
Each runtime request has candidate profile version, relevant fact IDs, job ID/content hash, locale, prompt version, model, run ID. Validate with Pydantic; reject unknown fields where practical. All agents return a structured result plus warnings and evidence IDs as relevant. Prompt files are planning artifacts; implement schemas in Phase 3.

| Module | Trigger | Required output |
| --- | --- | --- |
| Career strategist | Friday/on demand | target titles/companies, weekly plan, resume variants, metrics observations, next actions |
| Posting decoder | after deterministic prefilter | language, required/preferred skills, evidence-backed matches, gaps, role/seniority, eligibility flags, rubric ratings, recommendation |
| Resume tailor | qualified and selected job | selected variant, summary, skills, experience bullet edits with fact IDs, change explanations, missing metrics |
| Application tracker | state updates and weekly | software writes transitions and due dates; AI optionally summarizes trends |
| Cover letter engine | qualified and selected job | FR/EN opening alternatives, body <=160 words per language, closing, email version, fact references, company references |
| Warm outreach | candidate requests | first note <=60 words, follow-up, former colleague note, call questions, thank-you; draft only |
| Interview simulator | candidate requests | one question per turn, then structure/evidence/length feedback, refined truthful answer, final practice plan |
| Salary advisor | candidate requests | target, evidence/rationale, objection responses, benefit tradeoffs, closing draft; missing data questions |

## Discovery
Phase 2: manual import first; then public job-listing endpoints such as Greenhouse, Lever and Ashby after verifying current terms/docs; employer career pages where permitted. LinkedIn/Indeed alerts or candidate-provided job links/text, not logged-in scraping. Store source URLs, external identifiers, source timestamps, normalized location, employer/title, description, discovered/last seen times and language. Use canonical URL and source ID, plus cross-source duplicate fingerprint. No CAPTCHA evasion, automated LinkedIn outreach or account automation. No submissions through employer-only APIs.

Initial search terms: développeur logiciel, développeur .NET, développeur full stack, développeur d'applications, développeur back-end, développeur ERP, développeur intégration, développeur automatisation; English equivalents including Software Developer, Junior .NET Developer, Full Stack Developer, Application Developer, Backend Developer, Software Engineer I, ERP Developer and Automation Developer. Include 0–3 years as a preference, not a strict cutoff. Prospective targets (vacancies not verified): GIRO, Genetec, Workleap, Coveo, SAP, CAE, Bombardier, Airbus, Bell, Ericsson, Videotron, National Bank, Desjardins, Intact, CGI, Cofomo, Autodesk, Matrox, IBM, Tecsys, Petal, MEDFAR, Jubilant Radiopharma. Review any role-specific eligibility restrictions before considering.

## Scoring
Apply deterministic filtering for duplicates, excluded employer, clearly incompatible location, explicit disqualifiers and known salary maximum below CAD 80k. Unknown salary is not a rejection; record unknown and use a neutral compensation rating of 50/100 initially. For advertised ranges overlapping target, mark salary verification required. Unknown eligibility is a manual-review flag, not a guessed answer. Keep permanent preference and salary preference separate from technical fit.

Compute weighted score in software, each rating 0–100: technical fit 25%, relevant experience 20%, compensation 20%, stability 15%, growth 10%, location 5%, language 5%. Version rubric. Require evidence and rationale for each rating; don't imply calibrated probability. 80+ qualify for draft generation; 65–79 manual review; 50–64 low priority; below 50 archive. Eligibility blockers always override generation; unknown eligibility requires review. Allow overrides with reason; never infer compensation from model alone.

## Candidate facts / language / documents
Use private candidate/profile.json and preferences.json. Profile is user-reported or resume-sourced, not independently verified. Keep fact references when tailoring; no invented numeric results. Use Canadian French, with English primary for English-only postings, French primary for French/bilingual postings; generate both letters by default and only submit requested language. Base variants: .NET/full stack, backend/enterprise, AI automation, systems/integration. Never disclose private motivation or contract details by default; use neutral career goals rather than negative language about current employer. No use of protected professional titles absent confirmed entitlement. Store document version and selected facts; use candidate-approved contact information only when needed.

## Data model
- candidate profile and preferences: private JSON files (version/hash); don't duplicate whole profile in logs
- companies: id, name, canonical domain, career URL, source configuration
- jobs: id, company_id, source/site IDs, URLs, title, description, locale, location, salary min/max/currency, employment type, timestamps, content_hash, fingerprint
- evaluations: job_id, candidate hash, rubric version, structured ratings/evidence/gaps/decision, flags, prompt/model version
- documents: id, job_id, kind, locale, variant, version, facts, local path, approval status
- applications: id, job_id unique, document IDs, state, submission date, next action/due date, source, contact reference, receipt (manual)
- application_events: application_id, previous/new state, timestamp, reason
- contacts/communications: minimal user-provided contact info and draft state, due dates
- agent_runs: run ID, job ID, agent, versions, token usage, estimated cost, error category, timestamps; redact content/secrets
- weekly_metrics: week, counts and rates by source, language, resume version and score band

State machine: discovered → evaluated → qualified/manual review/archive → draft → pending review → approved → submitted (manually confirmed) → interview/rejected/closed → offer → accepted/declined. Follow-up due can be a derived reminder, not a terminal state. Approval is document-version-specific: editing invalidates approval. Never mark submitted until candidate confirms.

## UI and operations
Local dashboard with posting source, original text, score breakdown, salary/eligibility uncertainty, fact-checked FR/EN documents, editable drafts, export and application link, tracking and weekly summaries. No automatic external submission in MVP. Provide CSV export of up to 500+ applications with company, role, URL/source, date, document version, contact, state, next action and due date. Follow-up once after roughly 7–10 business days when appropriate; close or archive after 3–4 weeks of silence unless active process. User controls any outbound communication.

Daily schedule optional after testing: collect weekday mornings, dedup/filter, score, draft capped number, review evenings. Friday review: discovered, qualified, reviewed, submitted, responses, interviews, offers, time/cost; report denominators and small-sample caveats. Initial target 10–15 quality applications/week within 5 hours; adjust to opportunity availability. 

## Budget and security
CAD 50 preferred / 100 ceiling per month. Begin cheaply, local infrastructure. Track token usage and estimated USD-to-CAD conversions with explicit exchange-rate assumptions, configure model prices rather than hardcoding stale rates. Reserve budget before a model call; pause when estimate or limits unavailable/exhausted; configure provider-side limits where supported. Test without API keys or real data. Use least-privilege email access only if added later; redact personal data, do not log prompt bodies, keep database/docs outside Git. No external side effects from model output.
