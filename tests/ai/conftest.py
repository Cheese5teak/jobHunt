from datetime import UTC, date, datetime
from decimal import Decimal

import pytest
from alembic import command
from alembic.config import Config
from pydantic import BaseModel, HttpUrl
from sqlalchemy import text

from app.ai.mock_provider import MockProvider
from app.ai.pricing import Configuration, Price
from app.ai.schemas import ModelConfig, Task
from app.ai.service import AIService
from app.database import create_db_engine
from app.settings import ROOT, Settings


class Answer(BaseModel):
    ok: bool


def rows(engine):
    with engine.connect() as conn:
        return conn.execute(text("SELECT * FROM agent_runs ORDER BY rowid")).mappings().all()


@pytest.fixture
def db(offline):
    command.upgrade(Config(str(ROOT / "alembic.ini")), "head")
    engine = create_db_engine(Settings())
    yield engine
    engine.dispose()


@pytest.fixture
def task():
    return Task(agent="career_strategist", data={"subject": "Synthetic École"},
                schema_version="v1", cacheable=True)


@pytest.fixture
def price():
    # Deliberately artificial. 100 input and 100 output tokens reserve CAD 1.
    return Price(provider="mock", model="fixture", currency="CAD", verified_on=date(2025, 1, 1),
                 source=HttpUrl("https://pricing.invalid/example"),
                 input_per_million=Decimal("4000"), output_per_million=Decimal("6000"),
                 cached_per_million=Decimal("1000"))


@pytest.fixture
def build(db, price, task):
    def factory(*fixtures, attempts=1, cap=50, provider=None, prices=None, **kwargs):
        config = ModelConfig(provider="mock", model="fixture", max_input_tokens=100,
                             max_output_tokens=100, attempts=attempts)
        choices = Configuration(models={task.agent: config}, prices=(price,) if prices is None else prices)
        kwargs.setdefault("clock", lambda: datetime(2026, 1, 5, tzinfo=UTC))
        kwargs.setdefault("sleep", lambda _: None)
        return AIService(db, Settings(monthly_budget_cad=cap), choices,
                         provider or MockProvider(*fixtures), **kwargs)
    return factory
