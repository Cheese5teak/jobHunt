"""Private, local, simulation-only evaluation summaries."""

import argparse
import json
from pathlib import Path

from sqlalchemy.exc import SQLAlchemyError

from app.ai.errors import AIError
from app.database import create_db_engine
from app.settings import CandidateConfigError, Settings
from .repository import EvaluationError, history
from .service import evaluate


class Parser(argparse.ArgumentParser):
    def error(self, message):
        self.exit(2, '{"error":"invalid_arguments"}\n')


def main(argv=None):
    parser = Parser(description="Mock-only evaluation. Never use for real application decisions.")
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("evaluate", "show"):
        cmd = commands.add_parser(name)
        cmd.add_argument("--job-id", type=int, required=True)
        if name == "evaluate":
            cmd.add_argument("--dry-run", action="store_true", help="Prefilter only, no writes")
    commands.add_parser("list").add_argument("--limit", type=int, default=20)
    args = parser.parse_args(argv)
    engine = None
    try:
        if not 0 < getattr(args, "job_id", 1) < 2**63 or not 1 <= getattr(args, "limit", 1) <= 500:
            raise EvaluationError("invalid_arguments")
        settings = Settings()
        if not Path(settings.sqlite_url.database).is_file():
            raise EvaluationError("migration_required")
        engine = create_db_engine(settings)
        if args.command == "evaluate":
            result = evaluate(engine, settings, args.job_id, dry_run=args.dry_run)
            print(json.dumps(result))
            return int(result.get("evaluation_status") not in (None, "validated", "excluded"))
        if args.command == "show":
            rows = history(engine, args.job_id, limit=1)
            if not rows:
                raise EvaluationError("no_mock_evaluation")
            print(json.dumps(rows[0]))
        else:
            print(json.dumps({"mode": "mock", "results": history(engine, limit=args.limit)}))
        return 0
    except CandidateConfigError:
        error = "candidate_configuration"
    except EvaluationError as exc:
        error = str(exc)
    except (AIError, SQLAlchemyError, ValueError, OSError):
        error = "configuration_or_storage"
    finally:
        if engine:
            engine.dispose()
    print(json.dumps({"mode": "mock", "error": error}))
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
