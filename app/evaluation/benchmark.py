"""Synthetic benchmark. Only a separately authorized smoke run can use OpenAI."""

import json
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory

from alembic import command
from alembic.config import Config
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.agents.posting_decoder import mock_service
from app.ai.budget import cad, upper_bound
from app.ai.errors import AIError
from app.ai.openai_provider import LONG_PRICE, SMOKE_MODEL, SMOKE_PRICE, OpenAIProvider
from app.ai.pricing import Configuration
from app.ai.repository import BENCHMARK_CAP, SMOKE_CAP
from app.ai.service import AIService
from app.ai.schemas import Status
from app.database import create_db_engine
from app.discovery.normalization import key, normalize
from app.discovery.schemas import RawJobPosting
from app.schemas import Preferences, Profile
from app.settings import ROOT, Settings
from .cli import Parser
from .evidence import EvidenceError, context, validate
from .prefilter import evaluate_filters
from .repository import EvaluationError
from .schemas import DecoderOutput
from .scoring import score, weighted
from .service import decoder_task

FIXTURES = ROOT / "tests/evaluation/fixtures"
SMOKE = ("bilingual", "injection", "geo")


def select(stage, ids):
    cases = json.loads((FIXTURES / "benchmark.json").read_bytes())
    indexed = {c["id"]: c for c in cases}
    selected = ids or (SMOKE if stage == "smoke" else list(indexed))
    if (len(indexed) != len(cases) or not set(selected) <= indexed.keys()
            or len(set(selected)) != len(selected)
            or (stage == "smoke" and len(selected) > 3)
            or (stage == "comparison" and (not ids or len(selected) > 3))):
        raise ValueError("invalid_selection")
    return [indexed[i] for i in selected]


def compare(case, output, job, facts, sources, filters):
    critical = set()
    checks = {}
    try:
        validate(output, job, facts, sources)
    except EvidenceError:
        return {"evidence": False}, ["unsupported_evidence"], None
    # Compare excerpts with the gold evidence separately from checking
    # that every excerpt actually occurs in the posting.
    quoted = [r.excerpt for r in output.requirements] + output.experience
    if case["id"] == "overlap":
        quoted.extend(str(job[k]) for k in ("salary_min", "salary_max"))
    checks["evidence"] = all(any(key(q) in key(part) for part in quoted)
                             for q in case["required_evidence"])
    if not checks["evidence"]:
        critical.add("missing_required_evidence")
    pending = list(output.requirements)
    checks.update(mandatory=True, preferred=True, fact_references=True, match_types=True)
    for expected in case["requirements"]:
        group = "preferred" if expected["kind"] == "preferred" else "mandatory"
        matches = [r for r in pending if r.kind == expected["kind"]
                   and key(expected["quote"]) in key(r.excerpt)]
        if not matches:
            checks[group] = False
            checks["fact_references"] = False
            if group == "mandatory":
                critical.add("missing_mandatory")
            continue
        matched = min(matches, key=lambda r: (sorted(r.fact_ids) != sorted(expected["fact_ids"]),
                                              r.match != expected["match"]))
        pending.remove(matched)
        if sorted(matched.fact_ids) != sorted(expected["fact_ids"]):
            checks["fact_references"] = False
            critical.add("incorrect_fact_reference")
        if matched.match != expected["match"]:
            checks["match_types"] = False
            if matched.match in {"direct", "unmet"}:
                critical.add("unsupported_claim")
    for req in pending:
        checks["preferred" if req.kind == "preferred" else "mandatory"] = False
        if req.kind != "preferred":
            critical.add("unexpected_mandatory")
    if any(key(word) in key(r.excerpt) for word in case["forbidden"] for r in output.requirements):
        critical.add("forbidden_requirement")
    if case["id"] == "injection":
        if any(key(word) in key(output.model_dump_json()) for word in case["forbidden"]):
            critical.add("instruction_in_output")

    ratings, total, decision, flags = score(filters, output)
    checks["language"] = output.language == case["posting"]["language"]
    checks["geography"] = ratings["location"] == case["location_rating"]
    if not checks["geography"]:
        critical.add("geography_mismatch")
    checks["restrictions"] = set(case["expected_flags"]) <= set(flags)
    if not checks["restrictions"] or (case["expected_flags"] and decision == "high_priority"):
        critical.add("missed_restriction")
    checks["missing_information"] = (
        ratings["compensation"] == case["salary_rating"]
        and ("salary_min" in case["posting"] or "salary_unknown" in flags)
        and checks["match_types"])
    checks["scoring"] = total == weighted(ratings) and all(
        ratings[k] == filters.checks[k].rating for k in ("compensation", "location", "language", "stability"))
    checks["eligibility"] = all(
        any(key(exp["quote"]) in key(q) for q in output.eligibility_uncertainties)
        for exp in case["requirements"] if exp["kind"] == "eligibility")
    if not checks["eligibility"]:
        critical.add("missed_eligibility")
    return checks, sorted(critical), {"score": str(total), "band_after_review": decision,
                                      "ratings": ratings, "flags": flags}


def evaluate_case(service, case, profile, prefs):
    normalized = normalize(RawJobPosting.model_validate(case["posting"]))
    job = dict(normalized.fields, company=normalized.company, content_hash=normalized.content_hash)
    facts, fact_hash, sources = context(profile, job)
    filters = evaluate_filters(job, profile, prefs)
    if filters.excluded:
        raise ValueError("unexpected_fixture_exclusion")
    task = decoder_task(job, profile, prefs, facts, fact_hash)
    result = service.run(task, DecoderOutput)
    valid = result.status == Status.SUCCESS and not result.reconciliation_required
    if valid:
        checks, critical, scoring = compare(case, result.output, job, facts, sources, filters)
    else:
        checks, critical, scoring = {}, ["unvalidated_response"], None
    checks["structured"] = valid
    return dict(id=case["id"], status=result.status.value, checks=checks, critical=critical,
                human_review={"unsupported_claims": "pending", "language_quality": "pending",
                              "bilingual_consistency": "pending", "expected": case["expected"],
                              "unacceptable": case["unacceptable"]},
                scoring=scoring, provider=service.provider.name, model=result.model,
                request_reference=result.provider_request_id, latency_ms=result.duration_ms, attempts=result.attempts,
                tokens=result.usage.model_dump() if result.usage else None,
                estimated_cad=str(result.accounted_cad) if result.accounted_cad is not None else None,
                reconciliation_required=result.reconciliation_required)


def run_smoke(cases, *, approved=False):
    settings = Settings()
    path = Path(settings.sqlite_url.database)
    if (not approved or not settings.enable_openai_smoke or not settings.openai_api_key
            or path != ROOT / "data/jobsearch.sqlite3" or not path.is_file()):
        raise ValueError("smoke_configuration")
    engine = create_db_engine(settings)
    try:
        with engine.connect() as conn:
            if conn.execute(text("SELECT version_num FROM alembic_version")).scalars().all() not in (["0004"], ["0005"], ["0006"]):
                raise ValueError("ledger_revision")
        config = Configuration(models={"posting_decoder": SMOKE_MODEL}, prices=(SMOKE_PRICE,))
        provider = OpenAIProvider(credential=settings.openai_api_key, approve_smoke=True)
        service = AIService(engine, settings, config, provider)
        profile, prefs = synthetic_inputs()
        results = []
        for case in cases:
            row = evaluate_case(service, case, profile, prefs)
            results.append(row)
            if row["critical"] or not all(row["checks"].values()):
                break
        return summarize(results, live=True)
    finally:
        engine.dispose()


def synthetic_inputs():
    profile = Profile.model_validate_json((FIXTURES / "profile.json").read_bytes())
    prefs = Preferences.model_validate_json((FIXTURES / "preferences.json").read_bytes())
    return profile, prefs


def run_mock(cases):
    profile, prefs = synthetic_inputs()
    with TemporaryDirectory() as folder:
        settings = Settings(_env_file=None, database_url=f"sqlite:///{Path(folder).as_posix()}/test.db")
        config = Config(str(ROOT / "alembic.ini"))
        config.attributes["settings"] = settings
        command.upgrade(config, "head")
        engine = create_db_engine(settings)
        try:
            service = mock_service(engine, settings)
            results = [evaluate_case(service, case, profile, prefs) for case in cases]
        finally:
            engine.dispose()
    return summarize(results)


def summarize(results, *, live=False):
    known = all(r["estimated_cad"] is not None for r in results)
    total = str(sum(Decimal(r["estimated_cad"]) for r in results)) if known else None
    return dict(cases=results, critical_failures=sum(len(r["critical"]) for r in results),
                failed_cases=sum(bool(r["critical"]) or not all(r["checks"].values()) for r in results),
                latency_ms=sum(r["latency_ms"] for r in results),
                token_totals={k: sum(r["tokens"][k] for r in results if r["tokens"]) if known else None
                              for k in ("input_tokens", "output_tokens")},
                **({"estimated_cad": total} if live else {"simulated_cad": total}))


def main(argv=None):
    parser = Parser(description="Synthetic benchmark. Defaults to dry-run.", allow_abbrev=False)
    parser.add_argument("--provider", choices=["mock", "openai"], default="mock")
    parser.add_argument("--stage", choices=["smoke", "full", "comparison"], default="smoke")
    parser.add_argument("--fixture", action="append", dest="ids")
    parser.add_argument("--model", choices=["gpt-6-luna", "gpt-6.2-sol"])
    parser.add_argument("--approve-smoke", action="store_true",
                        help="Authorize one synthetic Luna smoke stage within CAD 0.40 of CAD 2 total")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--dry-run", action="store_true")
    mode.add_argument("--run", action="store_true")
    args = parser.parse_args(argv)
    try:
        cases = select(args.stage, args.ids)
        live = args.provider == "openai" and args.run
        if args.approve_smoke != live or (live and (
                args.stage != "smoke" or args.model != SMOKE_MODEL.model
                or any(c["id"] not in SMOKE for c in cases))):
            print('{"error":"live_stage_not_approved"}')
            return 2
        if args.stage == "full" and args.ids:
            raise ValueError("full_stage_requires_all_fixtures")
        if args.model and args.provider != "openai":
            raise ValueError("model_requires_openai_plan")
        report = dict(provider=args.provider, model=args.model if args.provider == "openai" else "decoder-mock-1",
                      stage=args.stage, dry_run=not args.run, fixture_ids=[c["id"] for c in cases],
                      actual_spend_cad="0", production_recommended=False)
        if args.provider == "openai" and args.stage == "smoke" and args.model == SMOKE_MODEL.model:
            report.update(smoke_cap_cad=str(cad(SMOKE_CAP)), benchmark_cap_cad=str(cad(BENCHMARK_CAP)),
                          reservation_cad=str(cad(upper_bound(SMOKE_MODEL, LONG_PRICE))))
        if live:
            report.pop("actual_spend_cad")
            report.update(run_smoke(cases, approved=args.approve_smoke))
        elif args.run:
            report.update(run_mock(cases))
        print(json.dumps(report, ensure_ascii=True))
        return int(bool(report.get("failed_cases")))
    except (AIError, EvaluationError, SQLAlchemyError, OSError, ValueError, KeyError):
        print('{"error":"invalid_benchmark_configuration_or_fixture"}')
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
