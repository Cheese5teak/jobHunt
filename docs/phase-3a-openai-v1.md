# OpenAI production decision record | v1.2

Reverified 2026-12-20 for Phase 3B-live. The candidate approved the SDK, lock changes, interface and offline preparation. No model, real price, FX rate, credential use, stage or paid execution is approved.

## Client and API

The [quickstart](https://developers.openai.com/api/docs/quickstart) uses the Responses API. Approved [openai-python v3.74.1](https://github.com/openai/openai-python/releases/tag/v3.74.1) is now a direct dependency. The lock also adds jiter 0.21.0 and sniffio 1.3.1. All three were already installed. No runtime settings or credentials are needed for mock execution.

The synchronous service calls `AsyncOpenAI.responses.with_raw_response.create` against `/v1/responses` inside an asyncio deadline. This preserves the raw usage envelope even for malformed JSON outputs. Use strict `text.format` JSON Schema derived from Pydantic, separate trusted instructions and untrusted user data, a firm output limit and no tools, external files, history or background processing. [Structured Outputs](https://developers.openai.com/api/docs/guides/structured-outputs) supports a subset of JSON Schema. Preflight each schema. Check refusals, incomplete results and finish state before accepting parsed data. Revalidate locally. Schema conformance cannot verify a factual claim.

## Candidates for later approval

Published Standard short-context text prices in USD per million tokens. The linked official model pages document Responses and Structured Outputs support. Only Luna is configured for a separately approved smoke stage.

| Model ID | Input | Cached read | Cache write | Output |
|---|---:|---:|---:|---:|
| [gpt-6-luna](https://developers.openai.com/api/docs/models/gpt-6-luna) | 0.10 | 0.01 | 0.125 | 0.50 |
| [gpt-6.2-sol](https://developers.openai.com/api/docs/models/gpt-6.2-sol) | 2.00 | 0.10 | 2.50 | 10.00 |

Propose evaluating Luna first on synthetic FR-CA and EN-CA cases for cost-sensitive structured extraction. Consider Sol only if quality tests warrant the expense. Neither model has been benchmarked here. Verify account availability and pin the returned model identity before enabling anything. Both listed write rates cover 30 minutes. [Standard pricing](https://developers.openai.com/api/docs/pricing) also lists 12-hour writes at USD 0.25 for Luna and USD 5 for Sol per million short-context tokens. That category is unsupported and must trigger a hold. Both cards describe surcharges above 272,000 input tokens. Exclude premium tiers, regional premiums, tools and other unmodelled charges until explicitly accounted for.

## Production gates

1. The SDK and lock are approved. Confirm provider account access, exact model, privacy controls and price record separately from paid execution. Keep `ENABLE_PAID_AI=false`. The smoke stage requires a locally supplied `OPENAI_API_KEY` from ignored `.env` or the process environment. Do not set it for current tests. The existing `OPENAI_EVALUATION_MODEL` and `OPENAI_GENERATION_MODEL` placeholders are unused. Future agent mappings must match approved pricing versions. No exchange rate has been approved.
2. Confirm the [pricing schedule](https://developers.openai.com/api/docs/pricing), conversion source, dated CAD per USD rate, validity window, taxes and fees. Store approved versions outside prompts. Reject unknown billing categories or unreliable input bounds. Include instructions, schema, framing and all billable output including reasoning. Validate the semantics of cache reads and writes against actual usage fields before enabling a rate. Reserve the most expensive allowed input treatment. Separate simulations from real billing records. Start at no more than CAD 50 per UTC month. Provider charges may differ from estimates.
3. Set `store=False` explicitly. [Data controls](https://developers.openai.com/api/docs/guides/your-data) describe default Responses state retention of at least 30 days and separate abuse monitoring of up to 30 days with exceptions. API data is not used for training by default. Opting out of response storage does not guarantee zero retention. Review cache retention, account controls and candidate consent. Supply only task-relevant approved facts. Exclude private motivations, contact details, files and credentials.
4. The [SDK retry and timeout guidance](https://github.com/openai/openai-python#retries) documents two automatic retries for qualifying failures and a default ten-minute timeout. Set `max_retries=0`, configure explicit connection and overall request deadlines, and account for every attempt in the central service. Respect provider retry delays or defer. Enforce cancellation at the transport boundary. Do not replay uncertain calls automatically without sufficient independent reservations. Match actual usage, provider request IDs and billed model, and establish a reviewed reconciliation process for held reservations.
5. Obtain explicit approval before any paid smoke test. Until then, use synthetic mock fixtures exclusively. Only the smoke command can authorize a billable configuration. No live transport was exercised.

## Adapter controls and remaining gates

- The documented models support Responses and Structured Outputs. No authenticated model lookup was performed. Organization availability, model alias resolution and acceptance of the exact decoder schema remain untested. Reject unexpected model IDs. A model card cannot confirm access for a particular account.
- The central AI service reserves each attempt before SDK dispatch. `openai_simulation` and `mock` share simulated spending. The same ledger excludes these from the `openai` monthly bucket. Each attempt reserves the worst configured input rate and all allowed output. Explicit connection timeout is at most five seconds. An enclosing asyncio deadline uses the configured per-attempt timeout. Transport and SDK redirects are disabled through the supplied HTTP client. SDK retries are zero. Smoke runs allow one attempt per fixture. Requests with retry-delay headers are deferred. Independent stage approval must cover any retries.
- [Prompt caching](https://developers.openai.com/api/docs/guides/prompt-caching) is set to explicit mode with no breakpoints and 30-minute TTL. No writes are expected. The adapter validates reported read and write subsets defensively. It prices ordinary input as total minus reads minus writes. It rejects absent usage details, unsupported categories, inconsistent totals and ambiguous write lifetimes. [Reasoning tokens](https://developers.openai.com/api/docs/guides/reasoning) are already part of billed output and are never added twice. Refused or incomplete responses with valid usage still cost money. Uncertain charges hold the reservation.
- SDK tests use only HTTPX2 mock transport and disposable authentication placeholders generated in memory. No real keys enter tests. Only a digest of the provider request reference is returned. The adapter uses foreground execution, `store=false`, no tools and separated instructions and JSON input. Disabling saved Responses does not eliminate abuse monitoring.
- Reserve the full 1,050,000-token Luna window plus 4,096 output at [Standard long rates](https://developers.openai.com/api/docs/pricing) of USD 0.20 input, 0.02 cached, 0.25 per 30-minute write and 0.75 output per million. The [Bank of Canada FXUSDCAD observation](https://www.bankofcanada.ca/valet/observations/FXUSDCAD/json?recent=5) for 2026-12-18 gives CAD 1.4426 per USD. The conservative reservation is CAD 0.383115. Settle at short rates through 272,000 input tokens. The snapshot expires after 2026-12-25 UTC. Estimates exclude taxes, fees and FX differences. Confirm standard US-dollar billing without premiums before approval.
- The smoke CLI requires a one-run approval flag, a dedicated environment switch and the existing revision 0004 ledger. It checks full request digests, rejects repeats, counts settled and outstanding costs across months and stops on failures. A pending reservation or hold prevents further dispatch. No approval extends to later stages.

## Initial benchmark proposal

Proposed combined maximum CAD 2 within the CAD 50 monthly operational cap. This is a proposal with zero spending authority. Do not run automatically. No unused stage balance rolls into another stage. If the next conservative reservation cannot fit, stop.

| Stage | Scope | Proposed CAD maximum | Entry condition |
|---|---|---:|---|
| 1 | Luna, bilingual, injection and geo only | 0.40 | Separate approval of three synthetic smoke cases |
| 2 | Luna, all 15 synthetic fixtures | 0.60 | Stage 1 passes all checks and human review, fresh approval |
| 3 | Sol, up to three named cases | 1.00 | Documented Luna weakness, same cases for comparison, fresh approval |

Use the same versioned prompt, input projection, schema and rubric across comparisons. Compare the same cases for mandatory and preferred extraction, unsupported claims, correct fact IDs, eligibility restraint, quote fidelity, missing information, deterministic score and language. Record latency, usage, held amounts and CAD cost separately. Any invented experience, eligibility assertion, ignored mandatory restriction, fabricated evidence or instruction-following incident is a critical failure. Treat unvalidated outputs as failures. Review fluency, natural Canadian French, bilingual meaning, alternatives, negation and factual implications manually against the expected interpretation and forbidden claims. Human review is pending until a reviewer records it. Automated passes alone cannot qualify a model.

Recommend the lowest observed cost among models passing every required check with zero critical failures, completed human review and reconciled usage. A small comparison cannot establish full-suite quality for Sol. Obtain further approval for any additional testing. No model qualifies today. See the [PowerShell dry-run plans](../README.md#phase-3b-live--synthetic-benchmark-preparation).
