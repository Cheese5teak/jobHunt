import pytest
import sqlalchemy as sa
from alembic import command
from alembic.config import Config

from app.database import create_db_engine
from app.settings import ROOT, Settings


def test_migration_and_constraints(job):
    cfg = Config(str(ROOT / "alembic.ini"))
    command.upgrade(cfg, "head")
    command.upgrade(cfg, "head")
    engine = create_db_engine(Settings())
    try:
        with engine.begin() as conn, engine.connect() as second:
            for connection in (conn, second):
                assert connection.exec_driver_sql("PRAGMA foreign_keys").scalar() == 1
            assert set(sa.inspect(conn).get_table_names()) == {
                "companies", "jobs", "evaluations", "applications", "application_events",
                "alembic_version", "agent_runs", "job_keys", "job_observations",
                "alert_messages", "alert_leads", "alert_sync",
            }
            conn.exec_driver_sql("INSERT INTO companies(name) VALUES ('Sample')")
            insert = sa.text(f"INSERT INTO jobs ({','.join(job)}) VALUES (:{',:'.join(job)})")
            with pytest.raises(sa.exc.IntegrityError):
                conn.execute(insert, job | {"company_id": 99})
            conn.execute(insert, job)
            for change in ({"external_id": "2"}, {"canonical_url": "https://example.invalid/2"}):
                with pytest.raises(sa.exc.IntegrityError):
                    conn.execute(insert, job | change)
            conn.exec_driver_sql("INSERT INTO applications(job_id) VALUES (1)")
            for sql in (
                "INSERT INTO applications(job_id) VALUES (1)",
                "UPDATE applications SET state='invalid'",
                "UPDATE applications SET state='submitted'",
                "INSERT INTO application_events(application_id,new_state) VALUES (99,'draft')",
                "DELETE FROM jobs WHERE id=1",
            ):
                with pytest.raises(sa.exc.IntegrityError):
                    conn.exec_driver_sql(sql)
        command.downgrade(cfg, "base")
        assert sa.inspect(engine).get_table_names() == ["alembic_version"]
        command.upgrade(cfg, "head")
        assert sa.inspect(engine).has_table("jobs")
    finally:
        engine.dispose()
