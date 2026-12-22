from datetime import UTC, datetime
import time

from pydantic import ValidationError
from sqlalchemy import Engine, text
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from .base import DiscoveryPage, JobSourceAdapter, SourceFailure
from .normalization import normalize
from .reporting import Report, Result, now
from .repository import persist
from .schemas import RawJobPosting


def check_schema(conn):
    if conn.scalar(text("SELECT version_num FROM alembic_version")) not in {"0002", "0003", "0004", "0005", "0006"}:
        raise SQLAlchemyError("Migration required")
    conn.commit()


def ingest(conn, items, report: Report, observed: datetime):
    if observed.tzinfo is None:
        raise ValueError("Expected timezone-aware observation")
    for item in items:
        index = len(report.records)
        try:
            raw = RawJobPosting.model_validate(item)
            normal = normalize(raw)
            with (conn.begin_nested() if report.dry_run else conn.begin()):
                if not report.dry_run:
                    conn.exec_driver_sql("BEGIN IMMEDIATE")
                result = persist(conn, raw, normal, observed.astimezone(UTC), index)
        except ValidationError as exc:
            known = set(RawJobPosting.model_fields)
            fields = {e["loc"][0] if e["loc"] and e["loc"][0] in known else "record"
                      for e in exc.errors(include_input=False, include_context=False)}
            result = Result(index=index, outcome="invalid", category="validation", fields=sorted(fields))
        except (ValueError, OverflowError, AssertionError, RecursionError):
            result = Result(index=index, outcome="invalid", category="normalization")
        except SQLAlchemyError as exc:
            category = "constraint" if isinstance(exc, IntegrityError) else "database"
            result = Result(index=index, outcome="database_error", category=category)
        report.records.append(result)


def import_records(engine: Engine, items, *, dry_run=False, clock=now, report=None) -> Report:
    report = report or Report(dry_run=dry_run)
    with engine.connect() as conn:
        check_schema(conn)
        if report.dry_run:
            # Explicit outer BEGIN is essential with sqlite3 legacy savepoint semantics.
            conn.exec_driver_sql("BEGIN")
        try:
            ingest(conn, items, report, clock())
        finally:
            if report.dry_run:
                conn.rollback()
    return report.finish()


def discover(engine: Engine, adapter: JobSourceAdapter, *, clock=time.monotonic) -> Report:
    config = adapter.config
    report = Report()
    end = clock() + config.deadline
    cursor = None
    seen = set()
    try:
        with engine.connect() as conn:
            check_schema(conn)
            for _ in range(config.pages):
                if clock() >= end:
                    raise SourceFailure("deadline")
                page = DiscoveryPage.model_validate(adapter.fetch_page(cursor))
                for diagnostic in page.diagnostics:
                    if diagnostic.severity == "error":
                        raise SourceFailure(diagnostic.category)
                    report.warnings.append(diagnostic.category)
                if any(item.source != config.source_name for item in page.postings):
                    raise SourceFailure("wrong_namespace")
                if clock() >= end:
                    raise SourceFailure("deadline")
                for item in page.postings:
                    if len(report.records) >= config.records:
                        raise SourceFailure("record_limit")
                    if clock() >= end:
                        raise SourceFailure("deadline")
                    ingest(conn, [item], report, page.observed_at)
                cursor = page.next_cursor
                if cursor is None:
                    break
                if cursor in seen:
                    raise SourceFailure("repeated_cursor")
                seen.add(cursor)
                if len(report.records) >= config.records:
                    raise SourceFailure("record_limit")
            else:
                raise SourceFailure("page_limit")
    except SourceFailure as exc:
        report.failures.append(exc.category)
    except (ValueError, KeyError, TypeError, RecursionError):
        report.failures.append("malformed_page")
    except SQLAlchemyError:
        report.failures.append("database")
    return report.finish()
