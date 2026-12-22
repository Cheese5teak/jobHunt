import pytest
from fastapi.testclient import TestClient

from app import documents
from app.main import app
from .conftest import read


@pytest.fixture
def client(engine, settings, monkeypatch, tmp_path):
    monkeypatch.setattr(documents, "OUTPUT", tmp_path / "packages")
    with TestClient(app, base_url="http://127.0.0.1:8000", headers={"X-Dashboard": "local"}) as c:
        yield c


def test_home_and_local_controls(client):
    assert client.get("/").status_code == 200
    assert client.get("/assets/dashboard.js").status_code == 200
    assert client.get("/assets/dashboard.css").status_code == 200
    assert client.get("/api/jobs").json() == []
    assert client.get("/api/jobs", headers={"host":"foreign.invalid"}).status_code == 403
    assert client.post("/api/jobs", json=read("job"), headers={"origin":"https://foreign.invalid"}).status_code == 403
    assert client.post("/api/jobs", json={"title":"unknown"}).status_code == 422
    assert client.get("/api/jobs/999").status_code == 404
    assert client.get("/health").json() == {"status":"ok"}


def test_dashboard_flow(client):
    def post(path, **body):
        result = client.post(url + path, json=body)
        assert result.status_code == 200, result.text
        return result.json()

    job = read("job")
    url = "/api/jobs"
    assert post("", **job)["outcome"] == "created"
    assert post("", **job)["outcome"] == "unchanged"
    assert len(client.get(url).json()) == 1
    url += "/1"
    assert client.get(url).json()["job"]["title"] == job["title"]
    assert post("/evaluate")["evaluation_status"] == "validated"
    assert client.get(url).json()["evaluation"]["ratings"]
    post("/generate")
    pkg = client.get(url).json()["package"]
    assert set(pkg["files"]) == set(documents.FILES)
    assert pkg["current"]
    assert client.post(url+"/tracking", json={"state":"submitted","confirmed":True}).status_code == 409
    post("/tracking", state="pending_review", version=pkg["version"])
    post("/tracking", state="approved", version=pkg["version"], confirmed=True)
    path = url + "/files/letter-fr-CA.txt"
    change = {"body":"Bonjour,\nUne modification.", "version":pkg["version"]}
    assert client.put(path, json=dict(change, body="word " * 160)).status_code == 422
    assert client.put(path, json=change).status_code == 200
    assert client.put(path, json=change).status_code == 409
    assert client.get(url).json()["tracking"]["state"] == "draft"
    assert client.get(path).text.endswith("Une modification.\n")
    assert "attachment" in client.get(path).headers["content-disposition"]
    assert client.get(url+"/files/package.json").status_code == 404
    version = client.get(url).json()["package"]["version"]
    post("/tracking", state="pending_review", version=version)
    post("/tracking", state="approved", version=version, confirmed=True)
    assert client.post(url+"/tracking", json={"state":"submitted","version":version}).status_code == 409
    post("/tracking", state="submitted", version=version, confirmed=True)
    post("/tracking", state="interview", next_action="Prepare", due_date="2027-01-14")
    detail = client.get(url).json()
    assert detail["tracking"]["submitted_at"]
    assert detail["tracking"]["due_date"] == "2027-01-14"
    assert detail["events"][0]["new_state"] == "interview"
    assert client.get("/api/jobs").json()[0]["state"] == "interview"
    assert client.put(path, json=dict(change, version=version)).status_code == 409


def test_external_edit_invalidates_approval(client, job_id):
    url = f"/api/jobs/{job_id}"
    assert client.post(url + "/generate").status_code == 200
    version = client.get(url).json()["package"]["version"]
    for state in ("pending_review", "approved"):
        result = client.post(url + "/tracking", json=dict(state=state, version=version, confirmed=True))
        assert result.status_code == 200
    resume = next(documents.OUTPUT.rglob("resume.txt"))
    resume.write_text("Edited separately", encoding="utf-8")
    assert client.get("/api/jobs").json()[0]["state"] == "draft"
    assert client.get(url).json()["tracking"]["state"] == "draft"
    response = client.post(url + "/tracking", json=dict(state="submitted", version=version, confirmed=True))
    assert response.status_code == 409
