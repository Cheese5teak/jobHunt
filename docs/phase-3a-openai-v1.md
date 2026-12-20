# OpenAI production decision record | v1.0

Reviewed 2026-12-20. Proposal only. No credentials, live requests, production prices or model selections are active. No dependency change is required for Phase 3A.

## Client and API

The [quickstart](https://developers.openai.com/api/docs/quickstart) uses the Responses API. If approved, add the official [openai-python v3.74.1](https://github.com/openai/openai-python/releases/tag/v3.74.1) after rechecking its support status, resolving and testing a new lock. This version is present in the existing Windows environment but absent from both project requirements files. The offline service never imports it.

Use synchronous `client.responses.parse` against `/v1/responses` with a reviewed Pydantic `text_format`, separate trusted instructions and untrusted user data, a firm output limit and no tools, external files, history or background processing. [Structured Outputs](https://developers.openai.com/api/docs/guides/structured-outputs) supports a subset of JSON Schema. Preflight each schema. Check refusals, incomplete results and finish state before accepting parsed data. Revalidate locally. Schema conformance cannot verify a factual claim.

## Candidates for later approval

Published Standard short-context text prices in USD per million tokens. The linked official model pages document Responses and Structured Outputs support. The prices are research evidence only.

| Model ID | Input | Cached read | Cache write | Output |
|---|---:|---:|---:|---:|
| [gpt-6-luna](https://developers.openai.com/api/docs/models/gpt-6-luna) | 0.10 | 0.01 | 0.125 | 0.50 |
| [gpt-6.2-sol](https://developers.openai.com/api/docs/models/gpt-6.2-sol) | 2.00 | 0.10 | 2.50 | 10.00 |

Propose evaluating Luna first on synthetic FR-CA and EN-CA cases for cost-sensitive structured extraction. Consider Sol only if quality tests warrant the expense. Neither model has been benchmarked here. Verify account availability and pin the returned model identity before enabling anything. Sol's example write rate covers 30 minutes. Its longer retention option costs more. Both cards describe surcharges above 272,000 input tokens. Exclude long context, premium tiers, regional premiums, tools and other unmodelled charges until explicitly accounted for.

## Production gates

1. Approve the SDK and lock change, provider, model, privacy policy and price record separately from any paid execution. Keep `ENABLE_PAID_AI=false`. A future adapter would require a locally supplied `OPENAI_API_KEY` from ignored `.env` or the process environment. Do not set it for current tests. The existing `OPENAI_EVALUATION_MODEL` and `OPENAI_GENERATION_MODEL` placeholders are unused. Future agent mappings must match approved pricing versions. No exchange rate has been approved.
2. Confirm the [pricing schedule](https://developers.openai.com/api/docs/pricing), conversion source, dated CAD per USD rate, validity window, taxes and fees. Store approved versions outside prompts. Reject unknown billing categories or unreliable input bounds. Include instructions, schema, framing and all billable output including reasoning. Validate the semantics of cache reads and writes against actual usage fields before enabling a rate. Reserve the most expensive allowed input treatment. Separate simulations from real billing records. Start at no more than CAD 50 per UTC month. Provider charges may differ from estimates.
3. Set `store=False` explicitly. [Data controls](https://developers.openai.com/api/docs/guides/your-data) describe default Responses state retention of at least 30 days and separate abuse monitoring of up to 30 days with exceptions. API data is not used for training by default. Opting out of response storage does not guarantee zero retention. Review cache retention, account controls and candidate consent. Supply only task-relevant approved facts. Exclude private motivations, contact details, files and credentials.
4. The [SDK retry and timeout guidance](https://github.com/openai/openai-python#retries) documents two automatic retries for qualifying failures and a default ten-minute timeout. Set `max_retries=0`, configure explicit connection and overall request deadlines, and account for every attempt in the central service. Respect provider retry delays or defer. Enforce cancellation at the transport boundary. Do not replay uncertain calls automatically without sufficient independent reservations. Match actual usage, provider request IDs and billed model, and establish a reviewed reconciliation process for held reservations.
5. Obtain explicit approval before any paid smoke test. Until then, use synthetic mock fixtures exclusively. No live AI client is implemented.
