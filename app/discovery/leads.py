"""Persist incomplete alerts separately and promote complete postings through discovery."""

from datetime import UTC, datetime
from email.errors import MessageError
import json
import re
from threading import Lock

import httpx2 as http
from sqlalchemy import text

from . import gmail
from .alerts import describe, identity, parse_message, safe_url
from .identity import canonicalize
from .base import SourceFailure
from .schemas import RawJobPosting
from .service import import_records

SYNC_LOCK = Lock()


def report():
    return dict(new=0, imported=0, duplicates=0, errors=[])


def row(engine, lead_id):
    with engine.connect() as conn:
        item = conn.execute(text("SELECT * FROM alert_leads WHERE id=:id AND job_id IS NULL"),
                            {"id": lead_id}).mappings().first()
    if not item:
        raise SourceFailure("lead_unavailable")
    return dict(item, fields=json.loads(item["fields"]))


def salary_fields(value):
    currency = re.search(r"\b(CAD|USD)\b", value, re.I)
    values = re.findall(r"(?<![\d.])(?:\d{1,3}(?:[ ,]\d{3})+|\d+)(?![\d.kK])", value)
    if not currency or not 1 <= len(values) <= 2 or re.search(r"\d\s*[kK]|\d[.]\d", value):
        return {}
    amounts = [int(x.replace(",", "").replace(" ", "")) for x in values if len(x) <= 16]
    if len(amounts) != 2 or amounts[1] < amounts[0]:
        return {}
    return dict(salary_min=amounts[0], salary_max=amounts[1], salary_currency=currency[1].upper())


def promote(engine, lead_id, changes, stats):
    lead = row(engine, lead_id)
    fields = dict(lead["fields"], **changes)
    replaced = {k: v for k, v in lead["fields"].items() if fields[k] != v}
    if replaced:
        fields["_extracted"] = replaced
    for k in ("original_url", "application_url"):
        if fields.get(k) and not safe_url(fields[k]):
            raise SourceFailure("unsafe_link")
    if not all(fields.get(k, "").strip() for k in ("title", "company_name", "original_url", "description")):
        raise SourceFailure("incomplete")
    raw = {k: v for k, v in fields.items() if k in RawJobPosting.model_fields}
    raw.update(salary_fields(fields.get("salary", "")))
    raw["source"] = "gmail:" + lead["source"]
    result = import_records(engine, [raw]).records[0]
    if result.outcome not in {"created", "unchanged", "updated"}:
        raise SourceFailure(result.outcome)
    with engine.begin() as conn:
        conn.execute(text("UPDATE alert_leads SET fields=:fields, job_id=:job WHERE id=:id"),
                     dict(fields=json.dumps(fields), job=result.job_id, id=lead_id))
    stats["duplicates" if result.outcome == "unchanged" else "imported"] += 1
    return result.job_id


def ingest_message(engine, account, mid, raw, stats, imported_ids=None, stages=None):
    source, cards = parse_message(raw)
    stamp = datetime.now(UTC).isoformat()
    if stages is not None:
        if not source:
            stages["rejected"] += 1
        elif not cards:
            stages["unsupported"] += 1
        stages["listings"] += len(cards)
        stages["incomplete"] += sum(
            not all(card.get(k) for k in ("title", "company_name", "original_url", "description"))
            for card in cards)
    if source and not cards:
        stats["errors"].append(source + ":unrecognized_alert")
        return
    ready = set()
    with engine.begin() as conn:
        conn.exec_driver_sql("BEGIN IMMEDIATE")
        inserted = conn.execute(text("""
            INSERT OR IGNORE INTO alert_messages VALUES (:account,:mid,:stamp)
        """), dict(account=account, mid=mid, stamp=stamp))
        if not inserted.rowcount:
            stats["duplicates"] += 1
            return
        for index, fields in enumerate(cards):
            k = identity(fields, source, mid, index)
            previous = conn.execute(text("SELECT * FROM alert_leads WHERE identity=:k"),
                                    {"k": k}).mappings().first()
            if previous:
                stats["duplicates"] += 1
                if previous["job_id"]:
                    continue
                stored = json.loads(previous["fields"])
                fields.update(stored)
                lead_id = previous["id"]
                conn.execute(text("UPDATE alert_leads SET fields=:f WHERE id=:id"),
                             dict(id=lead_id, f=json.dumps(fields)))
            else:
                existing = None
                if fields.get("original_url"):
                    existing = conn.scalar(text("""
                        SELECT job_id FROM job_keys WHERE namespace='' AND identifier=:url
                    """), {"url": canonicalize(fields["original_url"])})
                lead_id = conn.execute(text("""
                    INSERT INTO alert_leads(identity,source,message_id,discovered_at,fields,job_id)
                    VALUES (:k,:source,:mid,:stamp,:f,:job)
                """), dict(k=k, source=source, mid=mid, stamp=stamp, f=json.dumps(fields), job=existing)).lastrowid
                if existing:
                    stats["duplicates"] += 1
                    continue
                stats["new"] += 1
            if all(fields.get(f) for f in ("company_name", "title", "original_url", "description")):
                ready.add(lead_id)
    for lead_id in ready:
        try:
            job_id = promote(engine, lead_id, {}, stats)
            if imported_ids is not None:
                imported_ids.append(job_id)
        except SourceFailure as exc:
            stats["errors"].append(source + ":" + exc.category)


def sync(engine, settings, transport=None, *, imported_ids=None):
    if gmail.status(settings) != "authorized":
        raise SourceFailure("gmail_not_connected")
    if not SYNC_LOCK.acquire(blocking=False):
        raise SourceFailure("sync_busy")
    stats = report()
    stages = dict(matched=0, seen=0, fetched=0, rejected=0, unsupported=0, malformed=0,
                  listings=0, incomplete=0)
    started = datetime.now(UTC)
    scope, checkpoint = "gmail", None
    try:
        try:
            with transport or http.HTTPTransport(trust_env=False) as http_transport:
                mailbox = gmail.Gmail(settings, http_transport)
                scope = mailbox.scope
                with engine.connect() as conn:
                    checkpoint = conn.scalar(text("SELECT checkpoint FROM alert_sync WHERE scope=:s"), {"s":scope})
                fetched = 0
                for mid in mailbox.ids(checkpoint):
                    stages["matched"] += 1
                    with engine.connect() as conn:
                        seen = conn.scalar(text("""
                            SELECT 1 FROM alert_messages WHERE account=:a AND message_id=:m
                        """), dict(a=mailbox.account, m=mid))
                    if seen:
                        stages["seen"] += 1
                        stats["duplicates"] += 1
                        continue
                    if fetched >= settings.discovery_max_records:
                        stats["errors"].append("gmail:batch_limit")
                        break
                    fetched += 1
                    try:
                        raw = mailbox.raw(mid)
                        stages["fetched"] += 1
                        ingest_message(engine, mailbox.account, mid, raw, stats, imported_ids, stages)
                    except (MessageError, ValueError, TypeError, LookupError, RecursionError, AttributeError, AssertionError):
                        stages["malformed"] += 1
                        stats["errors"].append("gmail:malformed_alert")
                else:
                    if mailbox.empty_response:
                        stages["no_content"] = 1
                    if not stats["errors"] and not mailbox.empty_response:
                        checkpoint = int(started.timestamp())
        except SourceFailure as exc:
            stats["errors"].append("gmail:" + exc.category)
        except (ValueError, TypeError, KeyError, AttributeError):
            stats["errors"].append("gmail:invalid_response")
        stats["errors"] = sorted(set(stats["errors"]))
        with engine.begin() as conn:
            conn.execute(text("""
                INSERT OR REPLACE INTO alert_sync(scope,checkpoint,updated,report)
                VALUES (:scope,:stamp,:updated,:report)
            """), dict(scope=scope, stamp=checkpoint, updated=datetime.now(UTC).isoformat(), report=json.dumps(dict(stats, stages=stages))))
        return stats
    finally:
        SYNC_LOCK.release()


def overview(engine, settings):
    with engine.connect() as conn:
        last = conn.execute(text("SELECT updated,report FROM alert_sync ORDER BY updated DESC LIMIT 1")).first()
        pending = [dict(r, fields=json.loads(r["fields"])) for r in conn.execute(text("""
            SELECT id,source,discovered_at,fields FROM alert_leads WHERE job_id IS NULL ORDER BY id DESC
        """)).mappings()]
    for item in pending:
        item.update(describe(item["fields"]))
    return dict(connection=gmail.status(settings), updated=last.updated if last else None,
                report=json.loads(last.report) if last else report(), leads=pending)


def preview(engine, settings, transport=None):
    """Count ID-only searches without fetching bodies or moving any checkpoint."""
    if gmail.status(settings) != "authorized":
        raise SourceFailure("gmail_not_connected")
    with transport or http.HTTPTransport(trust_env=False) as network:
        mailbox = gmail.Gmail(settings, network)
        counts = {}
        for stage, query in (("query", mailbox.base_query), ("senders", mailbox.sender_query),
                             ("subjects", mailbox.query)):
            counts[stage] = sum(1 for _ in mailbox.ids(None, query))
            if mailbox.empty_response:
                counts["no_content"] = 1
            if not counts[stage]:
                return dict({"senders": 0, "subjects": 0, "incremental": 0, "seen": 0}, **counts)
        with engine.connect() as conn:
            checkpoint = conn.scalar(text("SELECT checkpoint FROM alert_sync WHERE scope=:s"), {"s":mailbox.scope})
            seen = set(conn.scalars(text("SELECT message_id FROM alert_messages WHERE account=:a"),
                                    {"a":mailbox.account}))
        matches = set(mailbox.ids(checkpoint))
        if mailbox.empty_response:
            counts["no_content"] = 1
        return dict(counts, incremental=len(matches), seen=len(matches & seen))
