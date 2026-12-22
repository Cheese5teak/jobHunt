"""One local, resumable preparation pass. No approval or submission authority."""
import json
from pathlib import Path
import re
from threading import Lock

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app import cv, documents
from app.agents import documents as drafts, posting_decoder
from app.ai import prompts
from app.discovery.identity import digest
from app.evaluation import repository, scoring
from app.evaluation.service import evaluate, preference_input
from app.settings import load_candidate

LOCK = Lock()


def package(job_id, cvs=None):
    if not (documents.OUTPUT / str(job_id) / "current.txt").is_file():
        return None
    info = documents.show(job_id)
    folder = Path(info["folder"])
    manifest = json.loads((folder / "package.json").read_bytes())
    files = {}
    for name in documents.FILES:
        path = folder / name
        if path.resolve() != path:
            raise ValueError("invalid_file")
        files[name] = path.read_text(encoding="utf-8")
    locale = manifest.get("cv_locale", info["primary"])
    selected = cv.fingerprint(locale) if cvs is None else cvs[locale]
    version = digest([folder.name, files, selected] if selected else [folder.name, files])
    return dict(version=version, cv=locale, cv_available=bool(selected), evaluation_id=manifest["evaluation_id"],
                primary=info["primary"], files=files, edited=info["edited"])


def tracking(conn, job_id):
    row = conn.execute(text("""
        SELECT state,submitted_at,next_action,due_date,document_ids FROM applications WHERE job_id=:id
    """), {"id": job_id}).mappings().first()
    return dict(row) if row else dict(state="discovered", document_ids=None)


def record(conn, job_id, old, new, version=None):
    params = dict(id=job_id, old=old, new=new, version=json.dumps(version) if version else None)
    conn.execute(text("""
        INSERT INTO applications(job_id,state,document_ids,submitted_at)
        VALUES (:id,:new,:version,CASE WHEN :new='submitted' THEN CURRENT_TIMESTAMP END)
        ON CONFLICT(job_id) DO UPDATE SET state=:new,document_ids=:version,
          submitted_at=CASE WHEN :new='submitted' THEN CURRENT_TIMESTAMP ELSE submitted_at END
    """), params)
    if old != new:
        conn.execute(text("""
            INSERT INTO application_events(application_id,previous_state,new_state)
            SELECT id,:old,:new FROM applications WHERE job_id=:id
        """), params)


def snapshot(engine, settings, ids=None):
    """Missing or stale results are pending, including interrupted jobs on restart."""
    profile, prefs = load_candidate(settings)
    cvs = {lang: cv.fingerprint(lang) for lang in cv.LOCALES}
    context = digest([profile.profile_version, profile.name, profile.verification_status,
                      profile.verified_fact_ids, sorted(profile.sources), preference_input(profile, prefs),
                      [f.model_dump(mode="json") for f in profile.facts], prefs.search.role_terms,
                      scoring.VERSION, posting_decoder.VERSION, drafts.VERSION,
                      [prompts.load(agent)[1] for agent in (*drafts.AGENTS, posting_decoder.AGENT)]])
    with engine.connect() as conn:
        rows = conn.execute(text("""
            SELECT j.id,j.title,j.locale,j.source_url,j.content_hash,j.description,c.name AS company,
                   a.preparation,coalesce(a.state,'discovered') AS state,
                   EXISTS (SELECT 1 FROM job_observations o WHERE o.job_id=j.id AND
                        o.source<>j.source AND o.content_hash<>j.content_hash) AS disputed
            FROM jobs j JOIN companies c ON c.id=j.company_id
            LEFT JOIN applications a ON a.job_id=j.id
            WHERE a.submitted_at IS NULL AND (a.state IS NULL OR a.state IN
              ('discovered','evaluated','qualified','manual_review','draft','pending_review','approved'))
            ORDER BY j.id
        """)).mappings().all()
    result = []
    for job in rows:
        if ids is not None and job["id"] not in ids:
            continue
        locale, conflict = cv.select(job)
        signature = digest([job["content_hash"], job["disputed"], context, cvs[locale]])
        status = json.loads(job["preparation"] or "{}")
        if status.get("signature") != signature:
            status = dict(status="pending", priority=None, flags=[], score=None, letters=False)
        elif status.get("letters"):
            try:
                folder = documents.package_dir(job["id"], status["folder"])
                present = (all((folder / f).is_file() for f in (*documents.FILES, "package.json"))
                           and (folder.parent / "current.txt").read_text(encoding="ascii").strip() == folder.name)
            except (OSError, ValueError):
                present = False
            if not present:
                status.update(status="failed", letters=False, flags=["missing_files"])
        result.append(dict(status, id=job["id"], title=job["title"], company=job["company"],
                           state=job["state"], locale=job["locale"], source_url=job["source_url"],
                           cv=locale, cv_available=bool(cvs[locale]), conflict=conflict,
                           signature=signature, content_hash=job["content_hash"]))
    return prefs, cvs, result


def queue(engine, settings):
    _, cvs, items = snapshot(engine, settings)
    for item in items:
        for field in ("signature", "content_hash", "folder"):
            item.pop(field, None)
    return dict(mode="mock", cvs={k:bool(v) for k,v in cvs.items()}, items=items)


def prepare_one(engine, settings, prefs, item, include_stretch):
    job_id = item["id"]
    evaluation = evaluate(engine, settings, job_id)
    if evaluation["evaluation_status"] not in ("validated", "excluded"):
        raise repository.EvaluationError("evaluation_failed")
    flags = list(evaluation["flags"])
    result = dict(signature=item["signature"], flags=flags, score=evaluation["score"],
                  letters=False, evaluation_id=evaluation["id"])
    if evaluation["evaluation_status"] == "excluded" or evaluation["decision"] == "blocked":
        return dict(result, status="excluded", priority="incompatible")

    job = repository.posting(engine, job_id)
    if job["content_hash"] != item["content_hash"]:
        raise repository.EvaluationError("posting_changed")
    if item["conflict"]:
        flags.append("cv_language_conflict")
    if re.search(r"\b(?:certification|certified|accréditation|certificat|licence|sponsorship|right to work|parrainage)\b",
                 job["description"], re.I):
        flags.append("check_credentials")
    if set(flags) & {"verify_eligibility", "source_conflict", "geographic_restriction",
                     "check_credentials", "cv_language_conflict", "current_employer_unknown"}:
        return dict(result, status="input", priority="input")

    title = job["title"].casefold().replace("-", " ")
    if not any(term.casefold().replace("-", " ") in title for term in prefs.search.role_terms):
        flags.append("role_review")
    band = scoring.band(float(evaluation["score"]))
    stretch = band in {"low_priority", "archive"} or set(flags) & {
        "role_review", "experience_review", "arrangement_unconfirmed", "location_needs_review",
        "contract_outside_preference"}
    priority = "stretch" if stretch else ("high" if evaluation["decision"] == "high_priority" else "standard")
    if stretch and not include_stretch:
        return dict(result, status="deferred", priority=priority)
    generated = documents.generate(engine, settings, job_id, evaluation=evaluation)
    folder = Path(generated["folder"])
    manifest = json.loads((folder / "package.json").read_bytes())
    if not item["cv_available"]:
        flags.append("missing_cv")
    if manifest["verify_facts"]:
        flags.append("verify_facts")
    if not manifest["files"]["letter-fr-CA.txt"]["fact_ids"]:
        flags.append("missing_experience")
    needs_input = set(flags) & {"missing_cv", "mandatory_unconfirmed", "verify_facts", "missing_experience"}
    return dict(result, status="input" if needs_input else "review",
                priority="input" if needs_input else priority, letters=True, folder=folder.name)


def save(engine, item, result, cvs):
    job_id = item["id"]
    pkg = package(job_id, cvs) if result.get("letters") else None
    with engine.begin() as conn:
        conn.exec_driver_sql("BEGIN IMMEDIATE")
        track = tracking(conn, job_id)
        old = track["state"]
        if track.get("submitted_at") or old == "archive":
            return
        if conn.scalar(text("SELECT content_hash FROM jobs WHERE id=:id"), {"id":job_id}) != item["content_hash"]:
            return
        new = old
        version = json.loads(track["document_ids"] or "null")
        if pkg:
            if pkg["evaluation_id"] != result["evaluation_id"]:
                raise repository.EvaluationError("stale_package")
            if version != pkg["version"] or old not in {"approved", "pending_review", "draft"}:
                new, version = "draft", pkg["version"]
        elif result["status"] != "failed":
            new, version = "manual_review", None
        record(conn, job_id, old, new, version)
        conn.execute(text("UPDATE applications SET preparation=:result WHERE job_id=:id"),
                     dict(id=job_id, result=json.dumps(result)))


def process(engine, settings, *, ids=None, retry=False, include_stretch=False, limit=100):
    summary = dict(processed=0, failed=0, skipped=0)
    with LOCK:
        prefs, cvs, items = snapshot(engine, settings, set(ids) if ids is not None else None)
        for item in items:
            eligible = (item["status"] == "failed" if retry else
                        item["status"] == "pending" or (include_stretch and item["status"] == "deferred"))
            if not eligible:
                summary["skipped"] += 1
                continue
            if summary["processed"] + summary["failed"] >= limit:
                break
            try:
                result = prepare_one(engine, settings, prefs, item, include_stretch)
                save(engine, item, result, cvs)
                summary["processed"] += 1
            except Exception:
                # A bad posting must not stop other jobs or leak raw provider/profile errors.
                summary["failed"] += 1
                try:
                    save(engine, item, dict(signature=item["signature"], status="failed", priority=None,
                                            score=None, flags=["processing_failed"], letters=False), cvs)
                except SQLAlchemyError:
                    # No checkpoint committed. The job remains pending for the next pass.
                    continue
    return summary
