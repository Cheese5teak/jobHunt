"""Generate or locate editable, simulated application packages. No submission path."""

import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app import cv
from app.agents import documents as drafts
from app.agents.posting_decoder import mock_service
from app.ai import prompts
from app.ai.errors import AIError
from app.ai.mock_provider import MockProvider
from app.ai.schemas import Reply, Status, Task
from app.database import create_db_engine
from app.discovery.identity import digest
from app.discovery.normalization import compact
from app.evaluation import evidence, repository
from app.evaluation.cli import Parser
from app.evaluation.schemas import DecoderOutput
from app.evaluation.service import evaluate
from app.settings import ROOT, CandidateConfigError, Settings, load_candidate

OUTPUT = ROOT / "output" / "applications"
FILES = ("resume.txt", "letter-fr-CA.txt", "letter-en-CA.txt")
NOTICE = "SIMULATION — Ne pas envoyer / Do not submit — Révision humaine requise / Human review required"


def package_dir(job_id, version):
    if not re.fullmatch("[0-9a-f]{64}", version):
        raise ValueError("invalid_version")
    path = OUTPUT / str(job_id) / version
    if path.resolve() != path:
        raise ValueError("invalid_storage")
    return path


def show(job_id):
    current = OUTPUT / str(job_id) / "current.txt"
    if not current.is_file():
        raise repository.EvaluationError("no_package")
    folder = package_dir(job_id, current.read_text(encoding="ascii").strip())
    manifest = json.loads((folder / "package.json").read_bytes())
    edited = []
    for name in FILES:
        if digest((folder / name).read_text(encoding="utf-8")) != manifest["files"][name]["hash"]:
            edited.append(name)
    return dict(job_id=job_id, mode="mock", review_required=True, edited=edited,
                primary=manifest["primary"], folder=str(folder), files=list(FILES))


def generate(engine, settings, job_id, *, evaluation=None):
    evaluation = evaluation or evaluate(engine, settings, job_id)
    if evaluation["evaluation_status"] != "validated" or evaluation["decision"] == "blocked":
        raise repository.EvaluationError("eligible_evaluation_required")
    job = repository.posting(engine, job_id)
    profile, prefs = load_candidate(settings)
    facts, fact_hash, sources = evidence.context(profile, job)
    with engine.connect() as conn:
        stored = conn.scalar(text("""
            SELECT evidence FROM evaluations WHERE id=:id AND job_id=:job AND mode='mock'
              AND content_hash=:content AND fact_hash=:facts AND evaluation_status='validated'
        """), dict(id=evaluation["id"], job=job_id, content=job["content_hash"], facts=fact_hash))
    if not stored:
        raise repository.EvaluationError("stale_evaluation")
    decoded = DecoderOutput.model_validate(json.loads(stored)["decoder"])
    evidence.validate(decoded, job, facts, sources)
    chosen = drafts.select_facts(decoded, facts)
    cv_locale, conflict = cv.select(job)
    primary = "en-CA" if decoded.language == "en-CA" else "fr-CA"
    verified = {f.id for f in profile.facts if f.source in profile.sources and
                (profile.verification_status == "verified" or f.id in profile.verified_fact_ids)}
    levels = {"fluent", "native", "bilingual", "bilingue", "courant", "avancé", "advanced",
              "professional", "professionnel", "c1", "c2", "b2"}
    languages = prefs.languages
    bilingual = (decoded.language == "bilingual" or
                 bool(re.search(r"\b(bilingual|bilingue|bilinguisme)\b", job["description"], re.I)))
    bilingual = bilingual and all(level.casefold() in levels for level in
                                  (languages.french_proficiency, languages.english_proficiency))
    title, company = compact(job["title"]), compact(job["company"])
    role = f"{title} — {company}"
    hashes = {agent: prompts.load(agent)[1] for agent in drafts.AGENTS}
    meta = dict(job_id=job_id, evaluation_id=evaluation["id"], flags=evaluation["flags"],
                mode="mock", review_required=True, primary=primary, variant=decoded.variant,
                source_url=job["source_url"], model=drafts.VERSION, prompts=hashes,
                cv_locale=cv_locale, cv_conflict=conflict, bilingual=bilingual,
                verify_facts=[f["id"] for f in chosen if f["id"] not in verified])
    version = digest([meta, role, profile.name, fact_hash, chosen, drafts.Draft.model_json_schema()])
    folder = package_dir(job_id, version)
    folder.parent.mkdir(parents=True, exist_ok=True)
    reused = all((folder / f).is_file() for f in (*FILES, "package.json"))
    if not reused:
        expected = [drafts.resume(role, chosen, primary),
                    *(drafts.letter(role, chosen, lang, verified=verified, bilingual=bilingual)
                      for lang in cv.LOCALES)]
        provider = MockProvider(*(Reply(provider="mock", model=drafts.VERSION,
                                        output=item.model_dump(mode="json"),
                                        usage={"input_tokens": 100, "output_tokens": 50})
                                  for item in expected))
        service = mock_service(engine, settings, provider=provider, model=drafts.VERSION,
                               agents=drafts.AGENTS)
        files = {}
        with TemporaryDirectory(dir=folder.parent) as temp:
            for name, draft in zip(FILES, expected, strict=True):
                agent = drafts.AGENTS[0] if draft.kind == "resume" else drafts.AGENTS[1]
                task = Task(agent=agent, job_id=job_id, job_hash=job["content_hash"],
                            schema_version=drafts.VERSION, locale=draft.locale,
                            candidate_fingerprint=fact_hash, profile_version=profile.profile_version,
                            fact_ids=tuple(f["id"] for f in chosen),
                            data=dict(role=role, variant=decoded.variant, facts=chosen))
                result = service.run(task, drafts.Draft)
                # Matching IDs alone cannot prove that generated prose is supported.
                if (result.status != Status.SUCCESS or result.reconciliation_required
                        or result.output != draft):
                    raise repository.EvaluationError("draft_failed")
                body = result.output.body
                if draft.kind == "resume":
                    # Keep source prose local. Only selected, attributed statements become bullets.
                    statements = {f.id: compact(f.text) for f in profile.facts if f.id in draft.fact_ids
                                  and f.kind in {"professional", "internship", "academic", "education"}}
                    body = drafts.resume(role, chosen, primary, statements=statements).body
                candidate = compact(profile.name)
                content = (f"{candidate}\n\n{body}" if draft.kind == "resume"
                           else f"{body}\n{candidate}")
                content = f"{NOTICE}\n\n{content}\n"
                files[name] = dict(hash=digest(content), fact_ids=draft.fact_ids, run_id=str(result.run_id))
                (Path(temp) / name).write_text(content, encoding="utf-8")
            manifest = dict(meta, version=version, files=files)
            (Path(temp) / "package.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2),
                                                     encoding="utf-8")
            if folder.exists():
                # Repair interrupted/missing files without replacing a user's edits.
                for name in (*FILES, "package.json"):
                    if not (folder / name).exists():
                        (Path(temp) / name).rename(folder / name)
            else:
                Path(temp).rename(folder)
    (folder.parent / "current.txt").write_text(version, encoding="ascii")
    return dict(show(job_id), reused=reused)


def main(argv=None):
    parser = Parser(description="Local simulated application drafts, always pending human review")
    parser.add_argument("command", choices=("generate", "show"))
    parser.add_argument("--job-id", type=int, required=True)
    args = parser.parse_args(argv)
    try:
        if not 0 < args.job_id < 2**63:
            raise ValueError("invalid_job")
        if args.command == "show":
            result = show(args.job_id)
        else:
            settings = Settings()
            if not Path(settings.sqlite_url.database).is_file():
                raise repository.EvaluationError("migration_required")
            engine = create_db_engine(settings)
            try:
                result = generate(engine, settings, args.job_id)
            finally:
                engine.dispose()
        print(json.dumps(result))
        return 0
    except repository.EvaluationError as exc:
        error = str(exc)
    except (AIError, CandidateConfigError, SQLAlchemyError, OSError, ValueError, KeyError, TypeError):
        error = "configuration_or_storage"
    print(json.dumps({"mode": "mock", "error": error}))
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
