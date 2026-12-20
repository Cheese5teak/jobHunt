import pytest
from alembic import command
from alembic.config import Config

from app.database import create_db_engine
from app.settings import ROOT, Settings


@pytest.fixture
def db(offline):
    command.upgrade(Config(str(ROOT / "alembic.ini")), "head")
    engine = create_db_engine(Settings())
    yield engine
    engine.dispose()


@pytest.fixture
def posting():
    return dict(company_name="  Atelier  École ", title=" Développeur ",
                description="  Écrire du code.\r\nTester.  ",
                original_url="https://EXAMPLE.invalid:443/Jobs/A?id=1&utm_source=secret#open",
                source="board:alpha", external_id="A")
