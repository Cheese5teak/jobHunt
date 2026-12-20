from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime
from decimal import Decimal
from threading import Barrier

from alembic import command
from alembic.config import Config
import pytest
from pydantic import ValidationError
from sqlalchemy import text

from app.ai.errors import ProviderTimeout
from app.ai.pricing import Configuration, Price
from app.ai.schemas import Reply, Status, Usage
from app.database import create_db_engine
from app.discovery.service import import_records
from app.settings import ROOT, Settings
from .conftest import Answer, rows


def test_conversion(price):
    params = price.model_dump()
    params["currency"] = "USD"
    for absent in ({}, {"cad_per_usd": Decimal("1.35")}):
        with pytest.raises(ValidationError):
            Price(**(params | absent))
    usd = Price(**dict(params, cad_per_usd=Decimal("1.35"), fx_date=date(2025, 1, 2)))
    assert usd.micro_cad(Usage(input_tokens=4, output_tokens=1, cached_input_tokens=2)) == 21600
    assert usd.version != price.version
    tiny = price.model_copy(update={"input_per_million": Decimal("0.0001")})
    assert tiny.micro_cad(Usage(input_tokens=1, output_tokens=0)) == 1
    assert Configuration.model_validate_json(Configuration(models={}, prices=(usd,)).model_dump_json()).prices == (usd,)


def test_price_gate(build, task, price):
    for prices in ((), (price, price), (price.model_copy(update={"verified_on": date(2099, 1, 1)}),)):
        service = build(prices=prices)
        assert service.run(task, Answer).status == Status.CONFIG
        assert service.provider.calls == 0


def test_operational_ceiling(build, task):
    service = build(cap=100)
    assert service.cap == 50_000_000
    disabled = build(cap=0)
    assert disabled.run(task, Answer).status == Status.BUDGET
    assert disabled.provider.calls == 0


def test_exact_limit_and_month_boundary(build, task):
    stamp = datetime(2026, 1, 31, 23, 59, tzinfo=UTC)
    full = Reply(provider="mock", model="fixture", output={"ok": True},
                 usage={"input_tokens": 100, "output_tokens": 100})
    service = build(full, cap=1, clock=lambda: stamp)
    assert service.run(task, Answer).accounted_cad == Decimal(1)
    assert service.run(task, Answer, bypass_cache=True).status == Status.BUDGET
    stamp = datetime(2026, 2, 1, tzinfo=UTC)
    assert service.run(task, Answer, bypass_cache=True).status == Status.SUCCESS
    assert service.run(task, Answer, bypass_cache=True).status == Status.BUDGET


def test_released_balance_and_retry(build, db, task):
    delays = []
    service = build(ProviderTimeout(), attempts=2, cap=3, sleep=delays.append)
    result = service.run(task, Answer)
    assert result.status == Status.SUCCESS and result.reconciliation_required
    assert result.accounted_cad is None and delays == [1]
    first, second = rows(db)
    assert first["run_id"] == second["run_id"]
    assert [first["attempt"], second["attempt"]] == [1, 2]
    assert first["state"] == "held" and second["accounted_micro_cad"] == 52000
    assert service.run(task, Answer, bypass_cache=True).status == Status.SUCCESS


def test_retry_needs_fresh_funds(build, task):
    service = build(ProviderTimeout(), attempts=3, cap=1)
    assert service.run(task, Answer).status == Status.BUDGET
    assert service.provider.calls == 1


def test_concurrent_reservation(build, db, task):
    services = [build(ProviderTimeout(), cap=1) for _ in range(4)]
    barrier = Barrier(4)

    def run(service):
        barrier.wait(timeout=5)
        return service.run(task, Answer).status

    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(run, services))
    assert results.count(Status.BUDGET) == 3
    assert results.count(Status.TIMEOUT) == 1
    assert sum(s.provider.calls for s in services) == 1
    assert sum(r["estimate_micro_cad"] for r in rows(db) if r["state"] == "held") == 1_000_000


def test_upgrade_preserves_discovery(offline):
    config = Config(str(ROOT / "alembic.ini"))
    command.upgrade(config, "0002")
    engine = create_db_engine(Settings())
    item = dict(company_name="Sample", title="Synthetic", description="Example",
                original_url="https://example.invalid/1", external_id="1")
    try:
        assert import_records(engine, [item]).summary()["created"] == 1
        command.upgrade(config, "head")
        assert import_records(engine, [item]).summary()["unchanged"] == 1
        with engine.connect() as conn:
            assert conn.scalar(text("SELECT count(*) FROM job_keys")) == 2
            assert conn.scalar(text("SELECT count(*) FROM job_observations")) == 1
            assert conn.scalar(text("SELECT count(*) FROM agent_runs")) == 0
            assert not conn.execute(text("PRAGMA foreign_key_check")).all()
    finally:
        engine.dispose()


def test_cache_write_ceiling_and_missing_breakdown(build, price, task, db):
    pricing = price.model_copy(update={"write_per_million": Decimal("8000")})
    reply = Reply(provider="mock", model="fixture", output={"ok": True},
                  usage={"input_tokens": 10, "output_tokens": 1,
                         "cached_input_tokens": 2, "cache_write_tokens": 3})
    blocked = build(reply, cap=1, prices=(pricing,))
    assert blocked.run(task, Answer).status == Status.BUDGET
    assert blocked.provider.calls == 0
    service = build(reply, prices=(pricing,))
    assert service.run(task, Answer).accounted_cad == Decimal("0.052")
    assert service.run(task, Answer, bypass_cache=True).status == Status.UNKNOWN
    _, settled, held = rows(db)
    assert settled["estimate_micro_cad"] == 1400000
    assert settled["cache_write_tokens"] == 3
    assert held["state"] == "held" and held["accounted_micro_cad"] is None


def test_token_overrun_never_accepted(build, task, db):
    reply = Reply(provider="mock", model="fixture", output={"ok": True},
                  usage={"input_tokens": 101, "output_tokens": 100})
    result = build(reply).run(task, Answer)
    assert result.status == Status.UNKNOWN and result.output is None
    assert rows(db)[0]["accounted_micro_cad"] == 1004000
