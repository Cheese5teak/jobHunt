"""Append-only simulation records in the existing evaluations table."""

from datetime import UTC, datetime
import json

from sqlalchemy import text

from app.discovery.identity import digest


class EvaluationError(Exception):
    pass


def posting(engine, job_id):
    with engine.connect() as conn:
        row = conn.execute(text("""
            SELECT j.*, c.name AS company, EXISTS (
                SELECT 1 FROM job_observations o
                WHERE o.job_id=j.id AND o.source<>j.source AND o.content_hash<>j.content_hash
            ) AS disputed
            FROM jobs j JOIN companies c ON c.id=j.company_id WHERE j.id=:id
        """), {"id": job_id}).mappings().first()
    if not row:
        raise EvaluationError("job_not_found")
    return dict(row)


SUMMARY = """SELECT id,job_id,mode,evaluation_status,score,decision,flags,
                    run_id,rubric_version,evaluated_at FROM evaluations WHERE mode='mock'"""


def summary(row):
    data = dict(row)
    data["flags"] = json.loads(data["flags"])
    return data


def history(engine, job_id=None, limit=20):
    where = " AND job_id=:job" if job_id else ""
    with engine.connect() as conn:
        return [summary(r) for r in conn.execute(
            text(SUMMARY + where + " ORDER BY id DESC LIMIT :limit"),
            {"job": job_id, "limit": limit}).mappings()]


def previous(engine, identity):
    with engine.connect() as conn:
        row = conn.execute(text(SUMMARY + " AND identity_key=:key"),
                           {"key": identity}).mappings().first()
        return summary(row) if row else None


def save(engine, meta, filters, status, decision, *, run_id=None, output=None,
         sources=None, ratings=None, score=None, flags=None):
    reusable = status in {"validated", "excluded"}
    identity = meta["identity_key"] if reusable else None
    # The original unique constraint includes candidate_hash. Extend that
    # context with preference/schema dependencies and isolate failed attempts.
    context = digest([meta["fact_hash"], meta["preference_hash"], meta["schema_version"],
                      identity or run_id])
    evidence = {"filter": filters.model_dump(mode="json")}
    gaps = []
    if output:
        evidence.update(decoder=output.model_dump(mode="json"), fact_sources=sources)
        gaps = [r.id for r in output.requirements if r.match in {"unconfirmed", "unmet"}]
    data = dict(meta, candidate_hash=context, identity_key=identity, mode="mock",
                run_id=run_id, evaluated_at=datetime.now(UTC).isoformat(),
                evaluation_status=status, decision=decision, score=str(score) if score is not None else None,
                evidence=json.dumps(evidence), ratings=json.dumps(ratings or {}),
                gaps=json.dumps(gaps), flags=json.dumps(flags if flags is not None else filters.flags))
    with engine.begin() as conn:
        conn.exec_driver_sql("BEGIN IMMEDIATE")
        current = conn.scalar(text("SELECT content_hash FROM jobs WHERE id=:job_id"), data)
        if current != meta["content_hash"]:
            raise EvaluationError("posting_changed")
        result = conn.execute(text("""
            INSERT INTO evaluations
                (job_id,content_hash,candidate_hash,rubric_version,ratings,evidence,gaps,
                 decision,flags,prompt_version,model_version,identity_key,fact_hash,
                 preference_hash,schema_version,model_config,run_id,evaluated_at,
                 evaluation_status,mode,score)
            VALUES (:job_id,:content_hash,:candidate_hash,:rubric_version,:ratings,:evidence,
                    :gaps,:decision,:flags,:prompt_version,:model_version,:identity_key,
                    :fact_hash,:preference_hash,:schema_version,:model_config,:run_id,
                    :evaluated_at,:evaluation_status,:mode,:score)
            ON CONFLICT(identity_key) DO NOTHING
        """), data)
        if result.rowcount:
            row = conn.execute(text(SUMMARY + " AND id=:id"),
                               {"id": result.lastrowid}).mappings().one()
        else:
            row = conn.execute(text(SUMMARY + " AND identity_key=:key"),
                               {"key": identity}).mappings().one()
        return dict(summary(row), reused=not result.rowcount)
