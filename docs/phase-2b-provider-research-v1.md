# Phase 2B | Greater Montréal provider selection

Version 1.0 · Official documentation reviewed 2026-12-20 · Research only · Awaiting candidate review

## Decision

**No provider is cleared for live ingestion.** Take **Lever** alone to the permissions review for a possible first adapter. Its Postings API documentation explicitly discusses third-party collection of published jobs. The remaining question is whether this independent tool may poll a specific employer and keep complete local revisions, including removed postings. The current database retains those revisions. Resolve this before implementation. Candidate approval cannot substitute for provider or employer permission.

Of the 19 named employers, only Workleap had a confirmed link to one of these three platforms, Greenhouse. No named employer was confirmed on Lever or Ashby. Two supplemental Montréal examples establish regional relevance without changing that denominator. If coverage must come exclusively from the named employers, keep manual import and revisit the shortlist. There is no evidence here of current vacancy counts, junior hiring rates or employment eligibility.

This review used documentation, legal pages and corporate careers pages. No provider collection requests, feed tests, account access, applications, messages or external writes were made. No private candidate data was needed. All endpoint paths below are documentation examples only.

## Access and use review

### Lever

- The [official Postings API](https://github.com/lever/postings-api#introduction) says “These jobs may be scraped by third parties.” This is the strongest published basis for third-party retrieval, limited to published postings. The introduction describes company job sites and browser cross-origin restrictions. It does not expressly grant retention, reuse or redistribution rights. Treat the wording as supporting a permission inquiry, not blanket permission to archive.
- [Lever terms](https://www.lever.co/legal/terms-of-service) and [Employ terms](https://www.employinc.com/terms-of-service) concern customer use and restrict competitive access and benchmarking. Neither establishes an independent job seeker's ongoing storage licence. No public GET attribution rule, retention period or redistribution grant was located. Check the specific employer's notices and conditions. Preserve employer, provider and hosted link, and prohibit republication.
- The [listing contract](https://github.com/lever/postings-api#api-methods) uses GET on `https://api.lever.co/v0/postings/{site}?mode=json&skip=0&limit=50`. EU deployments use a different host. The employer's hosted board identifies the region and site. No candidate login, employer key or API key is documented for this GET. No global search. Only use a verified board.
- Fields include posting ID, title, primary and additional locations, country, team, department, commitment, workplace type, plain/HTML descriptions, lists, closing text, hosted link and optional salary range, interval and currency. Reliable publication, modification and language fields are absent from the documented list schema. The application endpoint's throttling does not establish a GET quota. No numeric public read limit found.
- Offset pagination adds moderate complexity. With a proposed page size of 50 and a short-page stop, expect one request for 0–49 items, two for 50–99 and at most ten for 500 accepted items, before retries. Report a full final page at the cap as potentially truncated. A changing board can shift offsets.

### Greenhouse

- [Job Board API](https://docs.greenhouse.io/job-board.html#list-jobs) documents GET `https://boards-api.greenhouse.io/v1/boards/{board_token}/jobs?content=true`. The public job board URL supplies the token. No candidate or employer credentials for listing reads. The list returns all job posts with a total and no documented page cursor. Expect one GET per board per run. Rate limiting is explicitly possible but no numeric threshold is specified there.
- Fields include post ID distinct from internal job ID, title, URL, update time, language, location and employer-exposed metadata. Content mode adds encoded HTML, offices and departments. Do not assume custom fields, pay or a first-published date are present on the list. Low to moderate mapping effort, with entity handling and oversized boards as risks.
- The API describes publishing an organization's own careers pages. [Greenhouse legal centre](https://www.greenhouse.com/legal) and [subscription terms](https://www.greenhouse.com/master-subscription-agreement) address customers. [MyGreenhouse agreement](https://my.greenhouse.io/users/agreement) restricts automated use of that separate candidate service. It cannot be used as an API licence or generalized to every endpoint. No explicit third-party polling and archival grant found for this workflow. Exclude pending clarification. Check employer board rules, storage duration, redistribution and any branding conditions separately. No specific public list attribution requirement identified.

### Ashby

- [Job Postings API](https://developers.ashbyhq.com/docs/public-job-posting-api) documents GET `https://api.ashbyhq.com/posting-api/job-board/{JOB_BOARD_NAME}?includeCompensation=true`. Use the final hosted board path component. The public example requires no candidate login or employer credentials. One response for published jobs, no documented paging or numeric public GET quota. Estimate one GET per board per run.
- Includes title, department, team, locations, workplace type, employment type, last publication time, descriptions, job URL and optional compensation tiers. Exclude direct-link-only entries unless `isListed` is explicitly true. Avoid treating equity, bonus or location-specific tiers as universal base pay. Low retrieval complexity, moderate mapping complexity.
- [Ashby partner guidance](https://developers.ashbyhq.com/docs/integration-partners) explicitly declines support for aggregators using this Job Postings API and directs boards to other partner routes. [Customer terms §5](https://www.ashbyhq.com/resources/terms) constrain service use and do not grant this third-party use. Exclude this route. No independent archive, reuse or redistribution licence or specific public API attribution condition established. Partner permissions and employer listing choices would require separate verification.

For all three, the estimates assume one board per run and no individual detail requests. No per-read price was found for these public listing methods. Estimated incremental direct API spend is CAD 0 only if permission is available without a paid agreement. No paid route is in scope. Missing rate guidance never implies unlimited access. Do not copy, redistribute or retain postings beyond confirmed rights.

## Employer evidence

Each link is a corporate source or identified attempted entry point. High confidence means a named vendor or a direct vendor-hosted recruiting link for the stated function. Medium indicates indirect evidence. Unknown indicates insufficient evidence of the vendor. A front end, matching tool or profile service does not establish the underlying applicant tracking system or API access.

| Employer and source | Observed platform | Evidence and confidence |
|---|---|---|
| [GIRO](https://www.giro.ca/en-ca/careers) | Workday | High. Openings link to giro.wd10.myworkdayjobs.com. |
| [Genetec](https://www.genetec.com/careers) | Workable | High. Apply link to apply.workable.com. |
| [Coveo](https://www.coveo.com/en/company/careers) | Unknown | Corporate careers and [openings](https://www.coveo.com/en/company/careers/open-positions) pages did not establish a vendor. |
| [Workleap](https://workleap.com/careers) | Greenhouse | High. Apply link to job-boards.greenhouse.io. Montréal office mentioned. |
| [Tecsys](https://www.tecsys.com/career-opportunities) | Workable | High. Recruiting links to apply.workable.com. |
| [Autodesk](https://www.autodesk.com/careers/faq) | Workday | High. FAQ directs entry-level applicants to autodesk.wd1.myworkdayjobs.com. |
| [CAE](https://careers.cae.com/) | Unknown | Careers site and [corporate careers entry](https://www.cae.com/careers/) inaccessible with the research tool. |
| [Bombardier](https://jobs.bombardier.com/content/Privacy-Statement/?locale=en_US) | SAP SuccessFactors | High for processing. Recruiting privacy statement names this service provider. |
| [CGI](https://www.cgi.com/canada/en-ca/careersfaq) | Njoyn | High for candidate profiles and alerts. FAQ links to clients.njoyn.com. |
| [National Bank](https://www.nbc.ca/about-us.html) | Unknown | Corporate openings link to [emplois.bnc.ca](https://emplois.bnc.ca/). Destination unavailable to the tool. |
| [Desjardins](https://www.desjardins.com/en/careers.html) | Workday | High. Application link to desjardins.wd10.myworkdayjobs.com and Workday alert instructions. |
| [Intact](https://careers.intactfc.com/) | Paradox | High for career site. Footer credits paradox.ai. |
| [Morgan Stanley](https://www.morganstanley.com/people/experienced-professionals/) | Unknown | Experienced professional route and [search page](https://www.morganstanley.com/careers/career-opportunities-search) did not establish a vendor. |
| [Matrox](https://matrox.com/en/company/careers/) | UltiPro | High for Matrox Video. Open positions link to recruiting.ultipro.ca. |
| [Petal](https://www.petal-health.com/en/careers/) | Recruitee | High. Roles link to petalmd.recruitee.com. |
| [MEDFAR](https://www.medfarsolutions.com/en/careers) | SmartRecruiters | High. Jobs link to careers.smartrecruiters.com. |
| [Jubilant Radiopharma](https://www.jubilantradiopharma.com/cpage.aspx?mpgid=1223&pgid=1223) | Unknown | Group career portal at jubilantcareer.jubl.com. No underlying vendor established. |
| [Ericsson](https://www.ericsson.com/en/careers/hiring-process/ai) | Eightfold | High for matching only. Hiring process page explicitly identifies the matching technology. |
| [Bell](https://jobs.bell.ca/ca/en/) | Phenom site assets | Medium for front end. Careers images use cdn.phenompeople.com. Backend unknown. |
| [Mistplay (supplemental)](https://www.mistplay.com/careers) | Lever | High. Montréal headquarters and openings link to jobs.lever.co. [Product terms](https://www.mistplay.com/legal/terms-of-use) do not establish an employer board licence. |
| [Hopper (supplemental)](https://hopper.com/careers) | Ashby | High. Corporate page mentions Montréal and links applications to jobs.ashbyhq.com. |

## Weighted comparison

Permission is a pass/fail prerequisite. The figures below measure technical fit only, including excluded routes to show the trade-offs. No weighted result overrides the prerequisite. Coverage contributes 35 × confirmed named employers / 19. Supplemental examples and unknowns earn no points. Other columns use judgment ratings from 0 to 5, multiplied by the stated weight and divided by 5. Five means strong evidence of suitability.

| Provider | Named coverage 35 | Metadata 25 | Simplicity 20 | Reliability 10 | Cost 10 | Technical points / 100 | Live eligibility |
|---|---:|---:|---:|---:|---:|---:|---|
| Greenhouse | 1/19 | 4 | 4 | 3 | 4 | 51.84 | Excluded, third-party use unclear |
| Lever | 0/19 | 4 | 3 | 3 | 4 | 46.00 | Withheld, confirm use and retention |
| Ashby | 0/19 | 5 | 4 | 3 | 4 | 55.00 | Excluded, unsupported aggregation |

Ashby has the richest combination of compensation and location fields. Greenhouse provides language and update time. Lever has helpful pay and workplace fields but also offset paging and missing revision metadata. Reliability scores are neutral estimates given undocumented read quotas, no live measurement and either large single responses or pagination drift. Cost scores reflect unauthenticated reads without guaranteed pricing. The shortlist has weak confirmed coverage. The case for clarifying Lever first rests on its explicit third-party wording and a Montréal employer example, not its numerical rank.

## Conditional Lever implementation brief

Design only. None of the commands or settings below enable live access today. First obtain documented permission for the independent use, the specific board, collection frequency, retention of complete source revisions after removal, any deletion obligations and attribution. If permission requires retention controls absent from revision 0002, stop and review a compliant design before ingesting. Obtain separate candidate approval for implementation, then for a live test.

### Configuration and transport boundary

1. Add `app/discovery/adapters/lever.py` implementing the existing synchronous `JobSourceAdapter.fetch_page(cursor)`. Extend the frozen `SourceConfig` with reviewed site, region, employer name, permission reference, expiry/review date and per-board limits. Store approved aliases in local configuration with an empty default. Verify the exact hosted site from an employer link. Do not infer it from the employer name. Start with one global board only. Use `lever:global:{site}` as the namespace and preserve the posting ID as a string. Reject invalid site tokens, conflicting identities, arbitrary hostnames and user-supplied URLs.
2. Add a default-false `discovery_live_enabled` to `app/settings.py`. Require all of `DISCOVERY_LIVE_ENABLED=true`, an explicit CLI `--live`, a current approved board record and an authorized run mode. Fail before creating a network transport if any condition is absent. Keep all manual commands and tests offline even with the environment flag set. Never call `load_candidate`, read candidate files or send candidate parameters.
3. `http_client.Fetcher` currently accepts only `httpx2.MockTransport`. Keep that constructor path for tests. Add a guarded, context-managed production factory for the pinned HTTPX2 transport with certificate verification on, `trust_env=False`, `retries=0` and deterministic close. Do not simply remove the type check. Permit only GET to `https://api.lever.co:443/v0/postings/{approved-site}` with generated `mode=json`, `skip` and `limit`. No redirects, alternate ports, arbitrary paths, credentials, cookies, proxies, API keys or detail requests. Never fetch URLs from a response. Do not log request URLs, headers or bodies.
4. Reuse existing 5 s connect, 15 s read, three total attempts, minimum 1 s spacing, 30 s retry cap, 120 s run deadline, identity encoding and 2 MiB response limit. Start at one manually initiated scan per approved board per day or slower if required. Enforce stricter board limits across invocations. Use one monotonic deadline shared by service and transport. Recheck it before requests, between chunks and before writes. Current synchronous checks cannot preempt arbitrary blocking calls. Verify transport cancellation or impose a hard run bound before production. Retry only transient connection/timeouts, 429 and 500/502/503/504 with exponential backoff. Respect Retry-After or defer. Never retry 401/403 or redirects.
5. Use decimal offset cursors starting at 0, advance by raw page length, and stop on empty or short pages. Request at most 50 items per page, ten pages and 500 records, including malformed rows. Detect repeated page IDs even if offsets change. Report truncation or drift safely. The nominal budget is ten GETs, up to 30 attempts subject to the deadline. Do not infer closure from absence.

### Posting map and ingestion

| Lever evidence | RawJobPosting value |
|---|---|
| Approved board configuration | `company_name` and tenant-qualified `source` |
| `id`, `text`, `hostedUrl` | `external_id`, `title`, `original_url`. Require a stable posting ID and a valid matching hosted posting URL. Never substitute the application form. |
| `descriptionPlain`, list headings and content, `additionalPlain` | Build `description` in order, converting list markup to inert text with existing helpers. Use documented HTML counterparts when plain content is absent. Avoid doubling the opening. Set `description_format` to match. |
| `categories.location`, `categories.allLocations` | Preserve all explicit locations in stable order in the single location string. Flag lossy mapping. Never infer Montréal from remote status. |
| `categories.commitment`, `workplaceType` | `employment_type` and `work_arrangement`. Keep hours separate via existing normalization. Map unspecified to null. |
| `salaryRange.min/max/currency/interval` | `salary_min`, `salary_max`, `salary_currency`, `salary_period`. No conversion or estimates. |
| No documented reliable source fields | Leave `posted_at`, `updated_at` and `language` null. Use UTC page observation time only for discovery times. |

Validate each element independently. Skip missing identity or empty substantive content with a safe indexed invalid result. Optional missing values remain null. Treat the entire payload as untrusted. `DiscoveryPage` currently accepts only validated postings. Extend the page contract with indexed rejection data so malformed elements count toward caps and reconcile with report totals. Keep structural response errors fatal to the page. Filter errors to fixed categories and field names.

Return a `DiscoveryPage` to `service.discover`. Reuse `ingest`, normalization and `repository.persist` with separate posting transactions. Revision 0002 already supports `job_keys`, original links, raw mapped snapshots and conflict handling. Preserve primary-source precedence, flag conflicting IDs and treat matching fingerprints as advisory. Offset replay must remain idempotent. No new database, parallel writer or migration proposed. Without source revision dates a stale primary-source response cannot always be detected.

### Review and test sequence

- Add synthetic JSON fixtures under `tests/discovery/` for English and French Unicode, HTML lists, multiple locations, salaries, nulls, malformed rows, duplicate pages, changing offsets, same ID across tenants and conflicting links. Test mapping, exact GET path and headers, untrusted links, clock and sleep injection, record counts and no writes after rejected configuration. Extend existing mock tests for oversized streaming responses, deadlines, redirects, permission expiry, disabled flags, closed transports, 429 deferral, partial success, safe logging and candidate isolation. Keep the socket guard and temporary SQLite fixtures. No real provider data or live opt-in in pytest.
- Extend `app/discovery/cli.py` with a separate command. Proposed future invocation is `python -m app.discovery.cli discover --board <approved-alias> --live --smoke`. The current `discover()` commits valid rows. Add an explicit rollback-only mode using the existing manual dry-run transaction pattern before testing. Keep exit codes 0, 1 and 2. A rollback prevents local persistence but still sends a request.
- Only after separate explicit smoke approval, use a disposable migrated database and one approved board. Enable the flag for that process only, limit the smoke run to one GET, one attempt, one page and five items, with no pagination or follow-up. Inspect status, schema, safe counts and rollback. Stop on any denial, redirect, rate limit or unexpected format. Close transport, clear the flag, verify no rows persisted and record the result. Require a further decision before routine collection.

**Review stop.** Decide whether to pursue written clarification for Lever on a specific Montréal board. No contact or implementation is authorized by this record. Phase 3 remains outside scope.
