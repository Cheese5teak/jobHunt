import json

from alembic import command
from alembic.config import Config
import pytest
from sqlalchemy import text

from app.agents import posting_decoder
from app.agents.posting_decoder import mock_service
from app.ai import prompts
from app.ai.schemas import Task
from app.database import create_db_engine
from app.evaluation import scoring
from app.evaluation.cli import main
from app.evaluation.repository import history
from app.evaluation.schemas import DecoderOutput
from app.evaluation.service import evaluate
from app.settings import ROOT
from .conftest import add, count, read, write


@pytest.mark.parametrize("change,reason", [
    (dict(salary_min=60000, salary_max=70000), "below_target"),
    (dict(company_name="Example Excluded"), "excluded_employer"),
])
def test_exclusion(engine, settings, change, reason):
    jid = add(engine, read("job") | change)
    ai = mock_service(engine, settings)
    excluded = evaluate(engine, settings, jid, ai=ai)
    assert excluded["evaluation_status"] == "excluded" and reason in excluded["flags"]
    assert excluded["run_id"] is excluded["score"] is None
    assert evaluate(engine, settings, jid, ai=ai)["reused"]
    assert ai.provider.calls == count(engine, "agent_runs") == 0


def test_replay_and_update(engine, settings, job_id):
    old = evaluate(engine, settings, job_id)
    add(engine, read("job"))
    reused = evaluate(engine, settings, job_id)
    assert reused["id"] == old["id"] and reused["reused"]
    assert count(engine, "agent_runs") == 1
    assert add(engine, read("changed")) == job_id
    new = evaluate(engine, settings, job_id)
    assert new["id"] != old["id"] and new["run_id"] != old["run_id"]
    assert len(history(engine)) == count(engine, "agent_runs") == 2
    with engine.connect() as conn:
        row = conn.execute(text("SELECT * FROM evaluations WHERE id=:id"), new).mappings().one()
        assert row["fact_hash"] and row["preference_hash"] and row["schema_version"]
        assert row["mode"] == "mock" and row["rubric_version"] == scoring.VERSION
        assert json.loads(row["evidence"])["fact_sources"]["demo-cs"] == "demo"


@pytest.mark.parametrize("change", ["fact", "preferences", "model", "prompt", "schema", "rubric"])
def test_changes(engine, settings, job_id, monkeypatch, tmp_path, change):
    evaluate(engine, settings, job_id)
    ai = None
    if change == "fact":
        profile = read("profile")
        profile["facts"][0]["text"] = "Changed source fact"
        write(settings.candidate_profile_path, profile)
    elif change == "preferences":
        prefs = read("preferences")
        prefs["compensation"]["target_minimum_base_salary"] += 1
        write(settings.candidate_preferences_path, prefs)
    elif change == "model":
        ai = mock_service(engine, settings, model="alternate")
    elif change == "prompt":
        monkeypatch.setattr(prompts, "DIRECTORY", tmp_path)
        for name in ("shared_system", "posting_decoder"):
            (tmp_path / f"{name}.txt").write_text("Synthetic change")
    elif change == "schema":
        monkeypatch.setattr(posting_decoder, "VERSION", "updated")
    else:
        monkeypatch.setattr(scoring, "VERSION", "updated")
    assert not evaluate(engine, settings, job_id, ai=ai)["reused"]
    assert count(engine, "evaluations") == 2


def test_cli(engine, settings, job_id, capsys):
    args = ["evaluate", "--job-id", str(job_id)]
    assert main(args + ["--dry-run"]) == 0
    assert count(engine, "agent_runs") == count(engine, "evaluations") == 0
    assert main(args) == 0
    assert main(["list", "--limit", "5"]) == 0
    assert main(["show", "--job-id", str(job_id)]) == 0
    out = capsys.readouterr().out
    assert "mock" in out and "demo-cs" not in out and "private fixture marker" not in out
    assert main(["show", "--job-id", "999"]) == 2


def test_missing_configuration(engine, job_id, capsys, monkeypatch, tmp_path):
    monkeypatch.setenv("CANDIDATE_PROFILE_PATH", str(tmp_path / "absent"))
    assert main(["evaluate", "--job-id", str(job_id)]) == 2
    assert "candidate_configuration" in capsys.readouterr().out
    assert count(engine, "agent_runs") == 0


def test_upgrade_0003(settings):
    cfg = Config(str(ROOT / "alembic.ini"))
    command.upgrade(cfg, "0003")
    engine = create_db_engine(settings)
    try:
        jid = add(engine, read("job"))
        ai = mock_service(engine, settings)
        task = Task(agent="posting_decoder", data={"posting": read("job") | {"locale": "bilingual"},
                    "facts": []}, schema_version="test", job_id=jid, job_hash="fixture")
        run = ai.run(task, DecoderOutput)
        with engine.begin() as conn:
            conn.execute(text("INSERT INTO applications(job_id) VALUES (:id)"), {"id": jid})
            conn.exec_driver_sql("""INSERT INTO evaluations
                (job_id,content_hash,candidate_hash,rubric_version,ratings,evidence,gaps,
                 decision,flags,prompt_version,model_version) VALUES
                (1,'old','fixture','0','{}','{}','[]','review','[]','0','0')""")
        command.upgrade(cfg, "head")
        command.upgrade(cfg, "head")
        assert not history(engine)
        with engine.connect() as conn:
            assert conn.scalar(text("SELECT run_id FROM agent_runs")) == str(run.run_id)
            assert conn.scalar(text("SELECT job_id FROM applications")) == jid
            assert conn.scalar(text("SELECT job_id FROM job_observations")) == jid
            assert conn.scalar(text("SELECT id FROM jobs")) == jid
            assert not conn.exec_driver_sql("PRAGMA foreign_key_check").all()
        assert evaluate(engine, settings, jid)["evaluation_status"] == "validated"
        assert count(engine, "evaluations") == 2
    finally:
        engine.dispose()
