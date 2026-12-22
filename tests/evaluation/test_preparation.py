from fastapi.testclient import TestClient
import pytest
from sqlalchemy import text

from app import cv, documents, preparation
from app.database import create_db_engine
from app.discovery import leads
from app.main import app
from tests.discovery.test_alerts import alert, mail
from .conftest import add, count, read, write

PDF = b"%PDF-1.7\n1 0 obj\n<< /Type /Catalog >>\nendobj\n%%EOF\n"


@pytest.fixture
def ready(settings):
    profile = read("profile")
    profile["verified_fact_ids"] = ["demo-cs", "demo-web"]
    write(settings.candidate_profile_path, profile)
    prefs = read("preferences")
    prefs["languages"].update(english_proficiency="fluent", french_proficiency="courant")
    write(settings.candidate_preferences_path, prefs)
    for lang in cv.LOCALES:
        cv.register(lang, PDF)
    return settings


def test_gmail_to_queue(engine, ready, monkeypatch):
    def sync(db, settings, *, imported_ids):
        stats = leads.report()
        leads.ingest_message(db, "account", "id1", mail(alert(1, True)+alert(2)), stats, imported_ids)
        return stats
    monkeypatch.setattr(leads, "sync", sync)
    with TestClient(app, headers={"X-Dashboard":"local"}) as c:
        assert c.get("/assets/preparation.js").status_code == 200
        result = c.post("/api/discovery/sync?prepare=true").json()
        assert result["preparation"]["processed"] == 1
        assert len(c.get("/api/discovery").json()["leads"]) == 1
        assert len(c.get("/api/preparation").json()["items"]) == 1
        assert c.post("/api/discovery/sync?prepare=true").json()["duplicates"] == 1
        assert c.post("/api/preparation",json={}).json()["skipped"] == 1
        assert c.post("/api/jobs/1/tracking",json={"state":"submitted"}).status_code == 409
        assert c.post("/api/jobs/1/submit").status_code == 404
    assert count(engine,"jobs") == 1
    with engine.connect() as conn:
        assert not conn.scalar(text("SELECT count(*) FROM applications WHERE submitted_at IS NOT NULL"))
        assert not conn.scalar(text("SELECT count(*) FROM agent_runs WHERE provider!='mock'"))


def test_queue_recovery_and_change(engine,ready,monkeypatch):
    for i in range(3):
        add(engine,dict(read("job"),original_url=f"https://example.invalid/{i}"))
    original = documents.generate
    def fail(db, settings, job_id, **kwargs):
        if job_id == 2:
            raise OSError("private-error")
        return original(db,settings,job_id,**kwargs)
    monkeypatch.setattr(documents,"generate",fail)
    assert preparation.process(engine,ready) == dict(processed=2,failed=1,skipped=0)
    monkeypatch.setattr(documents,"generate",original)
    restarted = create_db_engine(ready)
    try:
        queue = preparation.queue(restarted,ready)
        assert [x["status"] for x in queue["items"]] == ["review","failed","review"]
        assert "private-error" not in str(queue)
        assert preparation.process(restarted,ready)["skipped"] == 3
        assert preparation.process(restarted,ready,retry=True)["processed"] == 1
        assert count(restarted,"agent_runs")==12
        assert count(restarted,"applications")==3
        assert count(restarted,"application_events")==3
        add(restarted,dict(read("changed"),original_url="https://example.invalid/0"))
        assert preparation.queue(restarted,ready)["items"][0]["status"] == "pending"
        assert preparation.process(restarted,ready)["processed"] == 1
        assert count(restarted,"applications")==3
    finally:
        restarted.dispose()


@pytest.mark.parametrize("language,extra,expected",[
    ("en-CA","","en-CA"),("fr-CA","","fr-CA"),("bilingual","","fr-CA"),
    (None,"","fr-CA"),("fr-CA","Please submit your CV in English.","en-CA"),
    ("en-CA","Veuillez fournir un CV en français.","fr-CA"),
    ("fr-CA","French and English. CV must be submitted in English.","en-CA")])
def test_cv_and_letters(engine,ready,language,extra,expected):
    job = read("job")
    job["language"] = language
    job["description"] += "\n"+extra
    job_id = add(engine,job)
    assert preparation.process(engine,ready,include_stretch=True)["processed"] == 1
    item = preparation.queue(engine,ready)["items"][0]
    assert item["cv"] == expected and item["cv_available"] and item["letters"]
    pkg = preparation.package(job_id)
    assert pkg["cv"] == expected
    assert pkg["primary"] == ("en-CA" if language == "en-CA" else "fr-CA")
    for name in documents.FILES[1:]:
        body = pkg["files"][name]
        assert "SIMULATION" in body and "Do not submit" in body
        assert "Sample Studio" in body and job["title"] in body and "demo-cs" in body
        assert len(body.split()) < 160
    if language == "bilingual":
        assert "French and English" in pkg["files"]["letter-en-CA.txt"]


def test_salary_and_review(engine,ready):
    for i,limits in enumerate([(None,None),(75000,90000),(60000,70000)]):
        add(engine,dict(read("job"),salary_min=limits[0],salary_max=limits[1],
                        original_url=f"https://example.invalid/{i}"))
    add(engine,dict(read("job"),description="Work permit required\nC# required"))
    assert preparation.process(engine,ready)["processed"] == 4
    unknown, overlap, below, permit = preparation.queue(engine,ready)["items"]
    assert unknown["letters"] and "salary_unknown" in unknown["flags"]
    assert overlap["letters"] and "salary_clarification" in overlap["flags"]
    assert below["priority"] == "incompatible" and not below["letters"]
    assert permit["priority"] == "input" and not permit["letters"]


def test_cv_registration(engine,settings,tmp_path):
    original = tmp_path / "source.pdf"
    original.write_bytes(PDF)
    with TestClient(app,headers={"X-Dashboard":"local"}) as c:
        assert c.post("/api/jobs?prepare=true",json=read("job")).json()["preparation"]["processed"] == 1
        item = c.get("/api/preparation").json()["items"][0]
        assert "missing_cv" in item["flags"] and "verify_facts" in item["flags"]
        assert "I worked with" not in preparation.package(1)["files"]["letter-en-CA.txt"]
        url = "/api/preparation/cv/fr-CA"
        headers = {"Content-Type":"application/pdf"}
        assert c.put(url,headers=headers,content=b"not a pdf").status_code == 422
        assert c.put(url,headers=headers,content=original.read_bytes()).status_code == 200
        assert c.get(url).content == original.read_bytes() == PDF
        assert c.get("/api/preparation").json()["items"][0]["status"] == "pending"
        assert c.post("/api/preparation",json={}).json()["processed"] == 1
        assert count(engine,"agent_runs") == 4
        assert c.get("/api/preparation/cv/xx").status_code == 404


def test_stretch_is_recoverable(engine,ready):
    add(engine,dict(read("job"),title="Senior backend developer"))
    preparation.process(engine,ready)
    item = preparation.queue(engine,ready)["items"][0]
    assert item["priority"] == "stretch" and not item["letters"]
    assert preparation.process(engine,ready,include_stretch=True)["processed"] == 1
    assert preparation.queue(engine,ready)["items"][0]["letters"]


def test_retry_missing_file_preserves_other_edits(engine,ready,job_id):
    preparation.process(engine,ready)
    folder = next((documents.OUTPUT / str(job_id)).glob("*/package.json")).parent
    (folder / "resume.txt").write_text("Local edit",encoding="utf-8")
    (folder / "letter-en-CA.txt").unlink()
    assert preparation.queue(engine,ready)["items"][0]["status"] == "failed"
    assert preparation.process(engine,ready,retry=True)["processed"] == 1
    assert (folder / "resume.txt").read_text(encoding="utf-8") == "Local edit"
    assert (folder / "letter-en-CA.txt").is_file()


def test_cv_change_invalidates_approval(engine,ready,job_id):
    with TestClient(app,headers={"X-Dashboard":"local"}) as c:
        assert c.post("/api/preparation",json={"ids":[job_id]}).json()["processed"] == 1
        path = f"/api/jobs/{job_id}"
        version = c.get(path).json()["package"]["version"]
        for state in ("pending_review","approved"):
            result = c.post(path+"/tracking",json=dict(state=state,version=version,confirmed=True))
            assert result.status_code == 200
        cv.register("fr-CA",PDF.replace(b"1.7",b"1.6"))
        assert c.get(path).json()["tracking"]["state"] == "draft"
        assert c.post(path+"/tracking",json=dict(state="submitted",version=version,confirmed=True)).status_code==409
