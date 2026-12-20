"""One posting per transaction. Use bound SQL to retain source date precision in SQLite."""

from datetime import UTC, date, datetime
import json

from sqlalchemy import Connection, text

from app.schemas import JobRecord
from .identity import URL_VERSION, digest
from .normalization import VERSION, Normalized, key
from .reporting import Result
from .schemas import RawJobPosting


def resolve(conn, raw, url):
    keys = [("", url)]
    if raw.external_id is not None:
        keys.append((raw.source, raw.external_id))
    ids = set()
    missing = []
    for namespace, value in keys:
        found = conn.scalar(text("SELECT job_id FROM job_keys WHERE namespace=:n AND identifier=:v"),
                            {"n": namespace, "v": value})
        if found is None:
            missing.append((namespace, value))
        else:
            ids.add(found)
    if len(ids) > 1:
        return None, None
    if not ids:
        return None, missing
    job = conn.execute(text("SELECT * FROM jobs WHERE id=:id"), {"id": ids.pop()}).mappings().one()
    # An ID alone is unsafe when two unrelated employers reuse a board-local number.
    if ("", url) in missing:
        owner = conn.scalar(text("SELECT name FROM companies WHERE id=:id"), {"id": job["company_id"]})
        if key(owner) != key(raw.company_name):
            return None, None
    if raw.external_id is not None and conn.scalar(text("""
        SELECT 1 FROM job_keys WHERE job_id=:id AND namespace=:n AND identifier<>:v
    """), {"id": job["id"], "n": raw.source, "v": raw.external_id}):
        return None, None
    return job, missing


def company_id(conn, name):
    matches = [row.id for row in conn.execute(text("SELECT id, name FROM companies"))
               if key(row.name) == key(name)]
    if len(matches) > 1:
        return None
    if matches:
        return matches[0]
    return conn.execute(text("INSERT INTO companies(name) VALUES (:name)"), {"name": name}).lastrowid


def source_date(value):
    if not value:
        return None
    return (date if len(value) == 10 else datetime).fromisoformat(value)


def revision_issue(job, raw):
    if job["source"] != raw.source:
        return "different_source"
    previous = source_date(job["updated_at"] or job["posted_at"])
    incoming = source_date(raw.updated_at or raw.posted_at)
    if not previous:
        return None
    if not incoming or (job["updated_at"] and not raw.updated_at):
        return "missing_revision"
    if type(previous) is not type(incoming):
        # A calendar date alone cannot order revisions within that day.
        before = previous.date() if isinstance(previous, datetime) else previous
        after = incoming.date() if isinstance(incoming, datetime) else incoming
        if after == before:
            return "incomparable_precision"
        return "older_revision" if after < before else None
    try:
        if incoming < previous:
            return "older_revision"
        if job["updated_at"] and incoming == previous:
            return "same_revision"
    except TypeError:
        return "incomparable_timezone"
    return None


def utc(value):
    stamp = datetime.fromisoformat(value)
    return stamp.astimezone(UTC) if stamp.tzinfo else stamp.replace(tzinfo=UTC)


def observe(conn, job_id, raw, normal, stamp):
    data = raw.model_dump()
    conn.execute(text("""
        INSERT INTO job_observations
          (job_id,source,external_id,original_url,canonical_url,posted_at,updated_at,
           first_seen,last_seen,content_hash,raw_json,rules,snapshot_hash)
        VALUES (:id,:source,:external_id,:original_url,:url,:posted_at,:updated_at,
                :stamp,:stamp,:hash,:raw,:rules,:snapshot)
        ON CONFLICT(job_id,snapshot_hash,rules) DO UPDATE SET
          last_seen=max(last_seen,excluded.last_seen)
    """), dict(data, id=job_id, url=normal.canonical_url, stamp=stamp.isoformat(),
               hash=normal.content_hash, raw=json.dumps(data, ensure_ascii=False),
               rules=f"normalization:{VERSION},url:{URL_VERSION}", snapshot=digest(data)))


def persist(conn: Connection, raw: RawJobPosting, normal: Normalized,
            observed: datetime, index: int) -> Result:
    job, missing = resolve(conn, raw, normal.canonical_url)
    if missing is None:
        return Result(index=index, outcome="identity_conflict", category="inconsistent_keys")
    first = utc(job["discovered_at"]) if job else observed
    last = max(observed, utc(job["last_seen_at"])) if job else observed
    job_id = job["id"] if job else None
    changed = not job or job["content_hash"] != normal.content_hash
    issue = revision_issue(job, raw) if job and changed else None
    company = job["company_id"] if job and (issue or not changed) else company_id(conn, normal.company)
    if company is None:
        return Result(index=index, outcome="identity_conflict", category="ambiguous_company")

    fields = normal.fields.copy()
    # Revision 0001 requires currency for salary amounts. Keep unlabelled amounts in evidence.
    if not fields["currency"]:
        fields.update(salary_min=None, salary_max=None)
    values = dict(fields, company_id=company, fingerprint=normal.fingerprint,
                  content_hash=normal.content_hash, modified_at=last.isoformat())
    identity = dict(source=raw.source, external_id=raw.external_id,
                    source_url=raw.original_url, canonical_url=normal.canonical_url)
    JobRecord(**{k: v for k, v in values.items() if k in JobRecord.model_fields and k != "posted_at"},
              **identity, posted_at=source_date(raw.posted_at), discovered_at=first, last_seen_at=last)
    if not job:
        values.update(identity, discovered_at=first.isoformat(), last_seen_at=last.isoformat())
        columns = ", ".join(values)
        binds = ", ".join(f":{k}" for k in values)
        job_id = conn.execute(text(f"INSERT INTO jobs ({columns}) VALUES ({binds})"), values).lastrowid
        outcome = "created"
    else:
        if changed and not issue:
            assignments = ", ".join(f"{k}=:{k}" for k in values)
            conn.execute(text(f"UPDATE jobs SET {assignments} WHERE id=:id"), dict(values, id=job_id))
            outcome = "updated"
        else:
            outcome = "revision_conflict" if issue else "unchanged"
        if not job["external_id"] and raw.external_id and raw.source == job["source"]:
            conn.execute(text("UPDATE jobs SET external_id=:external WHERE id=:id"),
                         dict(external=raw.external_id, id=job_id))
        if last > utc(job["last_seen_at"]):
            conn.execute(text("UPDATE jobs SET last_seen_at=:stamp WHERE id=:id"),
                         dict(stamp=last.isoformat(), id=job_id))

    for namespace, value in missing:
        conn.execute(text("INSERT INTO job_keys(namespace,identifier,job_id) VALUES (:n,:v,:id)"),
                     dict(n=namespace, v=value, id=job_id))
    observe(conn, job_id, raw, normal, observed)
    similar = conn.scalar(text("SELECT 1 FROM jobs WHERE fingerprint=:fp AND id<>:id LIMIT 1"),
                          dict(fp=normal.fingerprint, id=job_id))
    return Result(index=index, job_id=job_id, outcome=outcome, category=issue,
                  potential_duplicate=bool(similar))
