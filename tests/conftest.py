import json
import socket

import pytest

from app.settings import Settings


@pytest.fixture(autouse=True)
def offline(monkeypatch, tmp_path):
    def blocked(*args, **kwargs):
        pytest.fail("Unexpected network access")

    # Windows implements asyncio's internal socketpair over numeric loopback.
    connect = socket.socket.connect

    def local_only(sock, address):
        if isinstance(address, tuple) and address[0] in ("127.0.0.1", "::1"):
            return connect(sock, address)
        blocked()

    monkeypatch.setattr(socket.socket, "connect", local_only)
    for target in ("connect_ex", "sendto"):
        monkeypatch.setattr(socket.socket, target, blocked)
    monkeypatch.setattr(socket, "getaddrinfo", blocked)
    monkeypatch.setitem(Settings.model_config, "env_file", None)
    monkeypatch.setattr("app.application_form.REGISTRY", tmp_path / "application-answers.json")
    monkeypatch.setattr("app.cv.DIRECTORY", tmp_path / "cvs")
    monkeypatch.setattr("app.documents.OUTPUT", tmp_path / "applications")
    for key in Settings.model_fields:
        monkeypatch.delenv(key.upper(), raising=False)
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path.as_posix()}/private/test.db")
    for name in ("profile", "preferences"):
        monkeypatch.setenv(f"CANDIDATE_{name.upper()}_PATH", str(tmp_path / f"{name}.json"))


@pytest.fixture
def candidate(offline):
    settings = Settings()
    profile = dict(
        name="Sample", profile_version="test", verification_status="unverified",
        sources={"sample": "synthetic"}, links={},
        facts=[dict(id="fact1", source="sample", text="Synthetic fact", skills=[])],
        unconfirmed=[], privacy=dict(contact_details="none", employment_motivation="none"),
    )
    preferences = dict(
        location=dict(region="Sample", province="XX", country="CA"),
        compensation=dict(currency="CAD", target_minimum_base_salary=1, allow_unknown_salary=True),
        employment=dict(preferred_type="sample", allow_contract=False),
        work_arrangements=["sample"],
        languages=dict(supported=["fr-CA", "en-CA"], french_proficiency="sample",
                       english_proficiency="sample", generate_bilingual_letters=True),
        search=dict(urgency="test", weekly_hours=1, weekly_application_target=1,
                    exclude_current_employer=True, preferred_experience_years=dict(min=1, max=2)),
        budget=dict(currency="CAD", preferred_monthly_cost=0, maximum_monthly_cost=2),
        automation=dict(auto_discover=False, auto_evaluate=False, auto_generate_documents=False,
                        require_submission_approval=True, require_outreach_approval=True,
                        allow_automated_submission=False),
    )
    settings.candidate_profile_path.write_text(json.dumps(profile), encoding="utf8")
    settings.candidate_preferences_path.write_text(json.dumps(preferences), encoding="utf8")
    return settings


@pytest.fixture
def job():
    return dict(company_id=1, source="sample", external_id="1",
                source_url="https://example.invalid/job", canonical_url="https://example.invalid/job",
                title="Example", description="Sample", content_hash="hash", fingerprint="test",
                discovered_at="2025-01-01T00:00:00", last_seen_at="2025-01-01T00:00:00")
