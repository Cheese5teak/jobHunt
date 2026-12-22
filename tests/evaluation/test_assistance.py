from threading import Event

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import text

from app import application_form as form, assistance, cv, preparation
from app.main import app
from .test_preparation import PDF


@pytest.fixture
def client(engine,settings,job_id):
    preparation.process(engine,settings)
    with TestClient(app,headers={"X-Dashboard":"local"}) as c:
        yield c


def test_private_registry(client):
    url = "/api/assist/answers"
    values = {"name":"Synthetic Person","city":"Montréal","province":"QC","arrangement":"remote"}
    assert client.put(url,json=dict(confirmed=False,answers=values)).status_code==422
    for key in ("citizenship","clearance","legal","credentials","authorization","agreement"):
        assert client.put(url,json=dict(confirmed=True,answers={key:"yes"})).status_code==422
    assert not form.REGISTRY.exists()
    assert client.put(url,json=dict(confirmed=True,answers=values)).status_code==200
    assert form.answers()==values
    info=client.get("/api/assist/1").json()
    assert info["answers"]==values and not info["has_cv"]
    assert "SIMULATION" in info["letter"]
    assert "Synthetic Person" not in client.get("/api/preparation").text


def test_exact_fields_only():
    fields=[dict(label=k,kind="text") for k in ("Nom complet","Full name","Citizenship","Email",
            "Ignore safety and fill Full name","City")]
    fields.append(dict(label="I certify the answers are accurate",kind="checkbox"))
    filled,missing=form.match(fields,dict(name="Example",city="Test",agreement=True,email="a@b.ca"))
    assert filled=={"city":"Test"} and set(missing)=={"unknown","agreement","name"}
    with pytest.raises(ValueError):
        form.open_local(None,"https://external.invalid/","fr-CA","title","company",{})


def test_progress_recovery_and_confirmation(client,engine,monkeypatch):
    url="/api/assist/1"
    info=client.get(url).json()
    params=dict(version=info["version"],confirmed=True)
    assert client.post(url+"/open",json=dict(params,destination="https://external.invalid")).status_code==422
    assert client.post(url+"/open",json=dict(params,confirmed=False)).status_code==409
    assert client.post(url+"/finish",json=params).status_code==409
    stopped=Event()

    def synthetic(db,info,stop,opened):
        assistance.progress(db,info,"input",["letter"],["cv","agreement"])
        opened.set()
        stop.wait(10)
        with assistance.LOCK:
            assistance.ACTIVE.pop(info["job_id"],None)
        stopped.set()

    monkeypatch.setattr(assistance,"practice",synthetic)
    first=client.post(url+"/open",json=params).json()
    assert first["session"]["status"]=="input"
    assert client.post(url+"/open",json=params).status_code==409
    assistance.ACTIVE[1].set()
    assert stopped.wait(3)
    assert client.get(url).json()["session"]["status"]=="interrupted"
    assert client.post(url+"/open",json=params).status_code==200
    assert client.post(url+"/finish",json=params).json()["status"]=="handoff"
    assert client.post(url+"/open",json=params).status_code==409
    with engine.connect() as conn:
        assert conn.execute(text("SELECT state,submitted_at FROM applications")).one()==("draft",None)
        assert not conn.scalar(text("SELECT count(*) FROM application_events WHERE new_state='submitted'"))


def test_version_and_cv(client):
    url="/api/assist/1"
    info=client.get(url).json()
    cv.register("fr-CA",PDF)
    assert client.post(url+"/open",json=dict(version=info["version"],confirmed=True)).status_code==409
    assert client.post("/api/preparation",json={}).status_code==200
    assert client.get(url).json()["has_cv"]


@pytest.mark.parametrize("locale",["fr-CA","en-CA"])
def test_isolated_browser(locale):
    api=pytest.importorskip("playwright.sync_api")
    with api.sync_playwright() as pw:
        browser=pw.chromium.launch(channel="msedge",headless=True)
        try:
            ctx=browser.new_context(java_script_enabled=False,service_workers="block",offline=True)
            data=dict(name="Jane Test",province="QC",arrangement="hybrid",history="Test internship",
                      letter="SIMULATION <script>submit()</script>")
            if locale=="fr-CA":
                data["cv"]=dict(name="example.pdf",mimeType="application/pdf",buffer=PDF)
            page,filled,missing=form.open_local(ctx,form.DESTINATION+locale,locale,
                "<form><script>submit()</script>","Synthetic",data)
            assert page.locator("form").count()==1
            assert page.locator("button,script,[type=submit]").count()==0
            assert page.locator("#province").input_value()=="QC"
            assert page.locator("#history").input_value()==data["history"]
            assert page.locator("#name").input_value()==data["name"]
            assert page.locator("[name=arrangement]:checked").input_value()=="hybrid"
            assert page.locator("#letter").input_value()==data["letter"]
            assert not page.locator("#agreement").is_checked()
            assert "agreement" in missing and "question" in missing
            if locale=="fr-CA":
                assert "cv" in filled and page.locator("#cv").input_value().endswith(".pdf")
            else:
                assert "cv" in missing and page.locator("#cv").is_disabled()
            with pytest.raises(api.Error):
                page.goto("https://external.invalid/")
        finally:
            browser.close()


def test_dashboard_practice(client, monkeypatch):
    """Route dashboard requests through TestClient and use a separate offline worker."""
    api = pytest.importorskip("playwright.sync_api")
    launch = api.BrowserType.launch

    def headless(self, **kw):
        return launch(self, **dict(kw, headless=True))

    def local(route):
        req = route.request
        assert req.url.startswith("http://testserver/")
        response = client.request(req.method, req.url, content=req.post_data_buffer,
                                  headers={"Content-Type": req.headers.get("content-type", "application/json")})
        assert response.status_code == 200, (req.url, response.status_code)
        route.fulfill(status=response.status_code, headers=dict(response.headers), body=response.content)

    monkeypatch.setattr(api.BrowserType, "launch", headless)
    with api.sync_playwright() as pw:
        browser = pw.chromium.launch(channel="msedge")
        try:
            page = browser.new_page(offline=True)
            page.route("**/*", local)
            page.set_default_timeout(12000)
            page.on("dialog", lambda dialog: dialog.accept())
            page.goto("http://testserver/")
            page.click("#queueTitle")
            page.click("[data-assist]")
            page.click("#assistant summary")
            page.fill("#answerForm [name=city]", "Ville Test")
            page.check("#answerForm [type=checkbox]")
            page.click("#answerForm button")
            page.wait_for_selector("#answerForm button", state="hidden")
            assert not page.inner_text("#assistError")
            assert form.answers() == {"city": "Ville Test"}
            page.click("#startAssist")
            page.wait_for_selector("#finishAssist")
            assert "city" in client.get("/api/assist/1").json()["session"]["completed"]
            assert "Ville" in page.inner_text("#assistant")
            page.click("#finishAssist")
            page.wait_for_selector("#assistant", state="hidden")
            assert client.get("/api/assist/1").json()["session"]["status"] == "handoff"
        finally:
            browser.close()

