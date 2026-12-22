from app.agents import posting_decoder as decoder
from app.ai.cache import serialize
from app.ai.mock_provider import MockProvider
from app.ai.prompts import load
from app.ai.schemas import Status, Task
from app.discovery.identity import digest
from app.settings import load_candidate

from . import evidence, repository, scoring
from .prefilter import evaluate_filters
from .schemas import DecoderOutput


def preference_input(profile, prefs):
    return dict(location=prefs.location.model_dump(), compensation=prefs.compensation.model_dump(),
                arrangements=sorted(prefs.work_arrangements), languages=prefs.languages.model_dump(),
                preferred=prefs.employment.preferred_type, contract=prefs.employment.allow_contract,
                experience=prefs.search.preferred_experience_years.model_dump(),
                exclude=prefs.search.exclude_current_employer,
                current=profile.current_employer if prefs.search.exclude_current_employer else None)


def decoder_task(job, profile, prefs, facts, fact_hash):
    posting = {k: job[k] for k in ("title", "description", "locale", "location",
                                    "work_arrangement", "employment_type")}
    data = dict(posting=posting, facts=facts, provenance="reported_not_independently_verified",
                languages={"fr-CA": prefs.languages.french_proficiency,
                           "en-CA": prefs.languages.english_proficiency})
    if len(serialize(data).encode()) > 32768 or len(job["title"]) > 480:
        raise repository.EvaluationError("context_limit")
    return Task(agent=decoder.AGENT, data=data, job_id=job.get("id"), job_hash=job["content_hash"],
                schema_version=decoder.VERSION, candidate_fingerprint=fact_hash,
                profile_version=profile.profile_version, fact_ids=tuple(f["id"] for f in facts),
                locale=prefs.languages.default)


def evaluate(engine, settings, job_id, *, dry_run=False, ai=None):
    job = repository.posting(engine, job_id)
    profile, prefs = load_candidate(settings)
    filters = evaluate_filters(job, profile, prefs)
    if dry_run:
        return dict(job_id=job_id, mode="mock", dry_run=True, score=None,
                    excluded=filters.excluded, flags=filters.flags)
    preference_hash = digest(preference_input(profile, prefs))
    meta = dict(job_id=job_id, content_hash=job["content_hash"], rubric_version=scoring.VERSION,
                preference_hash=preference_hash, schema_version=decoder.VERSION,
                model_version="prefilter", model_config="{}", prompt_version="prefilter",
                fact_hash=digest([]))
    if not filters.excluded:
        ai = ai or decoder.mock_service(engine, settings)
        config = ai.configuration.models.get(decoder.AGENT)
        if not isinstance(ai.provider, MockProvider) or not config or config.provider != "mock":
            raise repository.EvaluationError("mock_required")
        facts, fact_hash, sources = evidence.context(profile, job)
        meta.update(fact_hash=fact_hash, model_config=config.model_dump_json(),
                    model_version=digest(config.model_dump()), prompt_version=load(decoder.AGENT)[1])
    meta["identity_key"] = digest(["mock", meta, DecoderOutput.model_json_schema(),
                                   filters.model_dump(), scoring.WEIGHTS])
    existing = repository.previous(engine, meta["identity_key"])
    if existing:
        return dict(existing, reused=True)
    if filters.excluded:
        return repository.save(engine, meta, filters, "excluded", "excluded")

    task = decoder_task(job, profile, prefs, facts, fact_hash)
    result = ai.run(task, DecoderOutput)
    run = str(result.run_id)
    if result.status != Status.SUCCESS or result.reconciliation_required:
        status = "reconciliation_required" if result.status == Status.SUCCESS else result.status.value
        return repository.save(engine, meta, filters, status, "manual_review", run_id=run)
    try:
        used = evidence.validate(result.output, job, facts, sources)
    except evidence.EvidenceError:
        return repository.save(engine, meta, filters, "invalid_evidence", "manual_review", run_id=run)
    ratings, score, decision, flags = scoring.score(filters, result.output)
    return repository.save(engine, meta, filters, "validated", decision, run_id=run,
                           output=result.output, sources=used, ratings=ratings, score=score, flags=flags)
