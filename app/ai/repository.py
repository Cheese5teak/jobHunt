"""Reservation and execution audit share one row per attempt."""

from datetime import datetime

from sqlalchemy import Engine, text
from sqlalchemy.exc import SQLAlchemyError

from .errors import LedgerError
from .schemas import Status, Usage


BENCHMARK_CAP = 2_000_000
SMOKE_CAP = 400_000


class Ledger:
    def __init__(self, engine: Engine):
        self.engine = engine

    def start(self, metadata: dict, attempt: int, stamp: datetime, *,
              estimate=0, cap=0, terminal: Status | None = None) -> bool:
        month = stamp.strftime("%Y-%m")
        started = stamp.isoformat()
        try:
            with self.engine.begin() as conn:
                # Serialize the check and insert across processes. Release the
                # write lock before any provider operation.
                conn.exec_driver_sql("BEGIN IMMEDIATE")
                if terminal is None:
                    used = conn.scalar(text("""
                        SELECT coalesce(sum(CASE WHEN state='settled' THEN accounted_micro_cad
                                                 ELSE estimate_micro_cad END),0)
                        FROM agent_runs
                        WHERE month_utc=:month AND (provider='openai')=:paid
                          AND state IN ('reserved','held','settled')
                    """), {"month": month, "paid": metadata["provider"] == "openai"})
                    if estimate <= 0 or used < 0:
                        raise LedgerError("invalid_budget")
                    if metadata["provider"] == "openai" and metadata["schema_version"] == "benchmark.smoke.v1":
                        # All stages share one allowance across invocations and UTC months.
                        total, smoke, attempts, blocked = conn.execute(text("""
                            WITH costs AS (
                                SELECT schema_version, state, fingerprint,
                                       CASE WHEN state='settled' THEN accounted_micro_cad
                                            ELSE estimate_micro_cad END AS cost
                                FROM agent_runs WHERE provider='openai'
                                  AND schema_version LIKE 'benchmark.%'
                                  AND state IN ('reserved','held','settled')
                            )
                            SELECT coalesce(sum(cost),0),
                                   coalesce(sum(cost) FILTER (WHERE schema_version='benchmark.smoke.v1'),0),
                                   count(*) FILTER (WHERE schema_version='benchmark.smoke.v1'),
                                   count(*) FILTER (WHERE state!='settled' OR fingerprint=:key)
                            FROM costs
                        """), {"key": metadata["fingerprint"]}).one()
                        if (blocked or attempts >= 3 or total + estimate > BENCHMARK_CAP
                                or smoke + estimate > SMOKE_CAP):
                            terminal = Status.BUDGET
                    if used + estimate > cap:
                        terminal = Status.BUDGET
                hit = terminal == Status.SUCCESS
                state = ("cache_hit" if hit else "blocked") if terminal else "reserved"
                conn.execute(text("""
                    INSERT INTO agent_runs
                    (run_id,attempt,agent,provider,model,job_id,prompt_hash,fingerprint,
                     schema_version,pricing_version,month_utc,started_at,completed_at,
                     status,error_category,state,estimate_micro_cad,accounted_micro_cad)
                    VALUES (:run_id,:attempt,:agent,:provider,:model,:job_id,:prompt_hash,
                            :fingerprint,:schema_version,:pricing_version,:month,:start,:end,
                            :status,:error,:state,:estimate,:cost)
                """), dict(metadata, attempt=attempt, month=month, start=started,
                           end=started if terminal else None, status=terminal or "running",
                           error=None if hit else terminal, state=state, estimate=estimate,
                           cost=0 if terminal else None))
                return terminal is None
        except SQLAlchemyError:
            raise LedgerError("reservation_failed") from None

    def finish(self, run_id: str, attempt: int, stamp: datetime, status: Status,
               usage: Usage | None, cost: int | None, category: str | None):
        try:
            with self.engine.begin() as conn:
                result = conn.execute(text("""
                    UPDATE agent_runs SET completed_at=:end, status=:status,
                        error_category=:error, state=:state, accounted_micro_cad=:cost,
                        input_tokens=:inputs, output_tokens=:outputs, cached_input_tokens=:cached,
                        cache_write_tokens=:writes
                    WHERE run_id=:run AND attempt=:attempt AND state='reserved'
                """), dict(run=run_id, attempt=attempt, end=stamp.isoformat(), status=status,
                           error=category, state="held" if cost is None else "settled", cost=cost,
                           inputs=usage.input_tokens if usage else None,
                           outputs=usage.output_tokens if usage else None,
                           writes=usage.cache_write_tokens if usage else None,
                           cached=usage.cached_input_tokens if usage else None))
                if result.rowcount != 1:
                    raise LedgerError("reservation_missing")
        except SQLAlchemyError:
            raise LedgerError("reconciliation_failed") from None
