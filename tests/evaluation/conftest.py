import json
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import text

from app.database import create_db_engine
from app.discovery.service import import_records
from app.settings import ROOT, Settings

FIXTURES = Path(__file__).parent / "fixtures"


def read(name):
    return json.loads((FIXTURES / f"{name}.json").read_bytes())


def write(path, value):
    path.write_text(json.dumps(value), encoding="utf8")


def count(engine, table):
    with engine.connect() as conn:
        return conn.scalar(text(f"SELECT count(*) FROM {table}"))


def add(db, data):
    result = import_records(db, [data]).records[0]
    assert result.job_id
    return result.job_id


@pytest.fixture
def settings(offline):
    config = Settings()
    write(config.candidate_profile_path, read("profile"))
    write(config.candidate_preferences_path, read("preferences"))
    return config


@pytest.fixture
def engine(settings):
    command.upgrade(Config(str(ROOT / "alembic.ini")), "head")
    db = create_db_engine(settings)
    yield db
    db.dispose()


@pytest.fixture
def job_id(engine):
    return add(engine, read("job"))
