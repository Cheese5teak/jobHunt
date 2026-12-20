"""Local discovery commands. Never load candidate records."""

import argparse
import json
from pathlib import Path
import sys

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.database import create_db_engine
from app.settings import Settings
from .manual import FileFailure, load
from .reporting import Report
from .service import check_schema, import_records


class Parser(argparse.ArgumentParser):
    def error(self, message):
        self.exit(2, "Invalid arguments. See --help.\n")


def arguments(argv):
    parser = Parser(description="Offline job discovery")
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("import-json", "import-text"):
        command = commands.add_parser(name)
        command.add_argument("--file", type=Path, required=True)
        if name == "import-text":
            command.add_argument("--metadata", type=Path, required=True)
        command.add_argument("--dry-run", action="store_true")
    listing = commands.add_parser("list-jobs")
    listing.add_argument("--limit", type=int, default=20)
    args = parser.parse_args(argv)
    if not 1 <= getattr(args, "limit", 20) <= 500:
        parser.error("limit")
    return args


def main(argv=None):
    args = arguments(argv)
    report = Report(dry_run=getattr(args, "dry_run", False))
    engine = None
    try:
        settings = Settings()
        if args.command != "list-jobs":
            records = load(args.file, getattr(args, "metadata", None),
                           settings.discovery_max_bytes, settings.discovery_max_records)
        if not Path(settings.sqlite_url.database).is_file():
            raise FileFailure("migration_required")
        engine = create_db_engine(settings)
        if args.command == "list-jobs":
            with engine.connect() as conn:
                check_schema(conn)
                rows = conn.execute(text("""
                    SELECT id,locale,discovered_at,last_seen_at FROM jobs
                    ORDER BY last_seen_at DESC,id DESC LIMIT :limit
                """), {"limit": args.limit})
                print(json.dumps([dict(row) for row in rows.mappings()]))
                return 0
        import_records(engine, records, report=report)
    except FileFailure as exc:
        report.failures.append(str(exc))
    except SQLAlchemyError:
        report.failures.append("database_or_migration")
    except (ValueError, OSError, RuntimeError):
        report.failures.append("configuration_or_file")
    finally:
        if engine:
            engine.dispose()
    print(json.dumps(report.finish().summary()))
    return report.exit_code()


if __name__ == "__main__":
    sys.exit(main())
