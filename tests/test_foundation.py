import json
import subprocess
import traceback

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.main import app
from app.schemas import JobRecord
from app.settings import ROOT, CandidateConfigError, Settings, load_candidate


def test_health(candidate, monkeypatch, caplog):
    monkeypatch.setenv("OPENAI_API_KEY", "secret-marker")
    with TestClient(app) as client:
        response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
    for value in ("secret-marker", "Synthetic fact"):
        assert value not in caplog.text


def test_config(candidate, tmp_path, monkeypatch):
    env = tmp_path / ".env"
    env.write_text("APP_PORT=8080\nOPENAI_API_KEY=unused\n", encoding="utf8")
    assert Settings(_env_file=env).app_port == 8080
    monkeypatch.setenv("APP_PORT", "8081")
    assert Settings(_env_file=env).app_port == 8081
    assert candidate.app_host == "127.0.0.1"
    assert not candidate.enable_paid_ai
    profile, prefs = load_candidate(candidate)
    assert profile.facts[0].id == "fact1"
    assert prefs.languages.default == "fr-CA"


@pytest.mark.parametrize("override", [
    dict(database_url="postgresql://example.invalid/test"),
    dict(database_url="sqlite://///server/file.db"),
    dict(app_port=65536), dict(app_host="0.0.0.0"), dict(enable_paid_ai=True),
    dict(monthly_budget_cad=60, monthly_hard_limit_cad=20),
])
def test_bad_settings(override):
    with pytest.raises(ValidationError):
        Settings(**override)


def test_startup_redaction(candidate, caplog):
    candidate.candidate_profile_path.write_text('{"private-marker":', encoding="utf8")
    with pytest.raises(CandidateConfigError) as exc:
        with TestClient(app):
            pytest.fail("Invalid configuration accepted")
    assert "private-marker" not in caplog.text + "".join(traceback.format_exception(exc.value))


def test_missing_file():
    with pytest.raises(CandidateConfigError):
        load_candidate(Settings())


def test_duplicate_facts(candidate):
    path = candidate.candidate_profile_path
    data = json.loads(path.read_bytes())
    data["facts"] *= 2
    path.write_text(json.dumps(data), encoding="utf8")
    with pytest.raises(CandidateConfigError):
        load_candidate(candidate)


@pytest.mark.parametrize("section,change", [
    ("budget", dict(preferred_monthly_cost=3)),
    ("languages", dict(supported=["fr-CA"])),
    ("automation", dict(require_submission_approval=False)),
    ("automation", dict(require_outreach_approval=False)),
    ("automation", dict(allow_automated_submission=True)),
    ("search", dict(weekly_hours="1")),
    ("search", dict(unexpected=True)),
])
def test_invalid_preferences(candidate, section, change):
    path = candidate.candidate_preferences_path
    data = json.loads(path.read_bytes())
    data[section].update(change)
    path.write_text(json.dumps(data), encoding="utf8")
    with pytest.raises(CandidateConfigError):
        load_candidate(candidate)


@pytest.mark.parametrize("change", [
    dict(title=" "), dict(source_url="file:///invalid"), dict(salary_min=10),
    dict(salary_min=10, salary_max=1, currency="CAD"), dict(locale="unknown"),
    dict(last_seen_at="2024-01-01T00:00:00"),
])
def test_job(job, change):
    assert JobRecord.model_validate_json(json.dumps(job)).salary_max is None
    with pytest.raises(ValidationError):
        JobRecord.model_validate_json(json.dumps(job | change))


def test_private_files_ignored():
    paths = ["candidate/profile.json", "candidate/preferences.json", ".env", ".env.local",
             "data/jobsearch.sqlite3", "data/imports/posting.txt", "data/imports/jobs.json", "data/test.db-wal", "logs/test.log", "output/test.txt"]
    ignored = subprocess.check_output(
        ["git", "check-ignore", "--no-index", *paths, ".env.example", "candidate/README.md"],
        cwd=ROOT, text=True,
    )
    assert set(ignored.splitlines()) == set(paths)
