from alembic import command
from alembic.config import Config
import sqlalchemy as sa

from app.database import create_db_engine
from app.settings import ROOT, Settings


def test_populated_upgrade(job):
    config = Config(str(ROOT / "alembic.ini"))
    command.upgrade(config, "0001")
    engine = create_db_engine(Settings())
    try:
        with engine.begin() as conn:
            conn.exec_driver_sql("INSERT INTO companies(name) VALUES ('Fixture')")
            columns = ", ".join(job)
            values = ", ".join(f":{k}" for k in job)
            conn.execute(sa.text(f"INSERT INTO jobs(id,{columns}) VALUES (42,{values})"), job)
            conn.exec_driver_sql("INSERT INTO applications(job_id) VALUES (42)")
        command.upgrade(config, "head")
        with engine.begin() as conn:
            assert conn.exec_driver_sql("PRAGMA foreign_keys").scalar() == 1
            assert conn.exec_driver_sql("SELECT job_id FROM job_keys").scalars().all() == [42, 42]
            assert conn.exec_driver_sql("SELECT original_url FROM job_observations").scalar() == job["source_url"]
            assert conn.exec_driver_sql("SELECT job_id FROM applications").scalar() == 42
            assert not conn.exec_driver_sql("PRAGMA foreign_key_check").all()
        command.downgrade(config, "0001")
        with engine.connect() as conn:
            assert conn.exec_driver_sql("SELECT job_id FROM applications").scalar() == 42
            assert conn.exec_driver_sql("SELECT id FROM jobs").scalar() == 42
    finally:
        engine.dispose()
