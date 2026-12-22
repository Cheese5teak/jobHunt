import base64
from email.message import EmailMessage
import json
from urllib.parse import parse_qs

from fastapi.testclient import TestClient
import httpx2 as http
import pytest
from sqlalchemy import text

from app.discovery import alerts, enrichment, gmail, leads
from app.discovery.base import SourceFailure
from app.main import app
from app.settings import Settings

LINK = "https://www.linkedin.com/jobs/view/123?utm_source=alert"
ENDPOINT = "https://careers.example.org/jobs/123"


def mail(body, source="linkedin.com", kind="plain", subject="New job alerts"):
    msg = EmailMessage()
    msg["From"] = f"Alerts <alerts@notify.{source}>"
    msg["Subject"] = subject
    msg.set_content(body, subtype=kind)
    return msg.as_bytes()


def alert(i=123, full=False):
    return (f"Title: Developer {i}\nCompany: Atelier\nLocation: Montréal\nLanguage: fr-CA\n"
            f"Salary: CAD 80,000 – 95,000\nURL: https://www.linkedin.com/jobs/view/{i}?utm_source=alert\n"
            f"Apply: https://careers.example.org/apply/{i}\n"
            + ("Full description: C# required. Build and maintain our internal tools, write automated tests, review changes and collaborate with other developers.\n" if full else "Description: C#…\n"))


def count(db, table):
    with db.connect() as conn:
        return conn.scalar(text(f"SELECT count(*) FROM {table}"))


@pytest.fixture
def configured(tmp_path, monkeypatch):
    monkeypatch.setattr(gmail, "DIRECTORY", tmp_path)
    monkeypatch.setattr(enrichment, "PERMISSIONS", tmp_path / "enrichment.json")
    monkeypatch.setattr(enrichment, "READY", {})
    monkeypatch.setenv("GMAIL_ENABLED", "true")
    monkeypatch.setenv("GMAIL_LABEL_IDS", "Label_a,INBOX")
    monkeypatch.setenv("GMAIL_QUERY", "newer_than:10d")
    (tmp_path / "credentials.json").write_text(json.dumps({"installed": {
        "client_id": "test-client", "client_secret": "private-client"}}))
    (tmp_path / "token.json").write_text(json.dumps({"refresh_token": "private-refresh"}))
    return Settings()


def test_formats():
    source, items = alerts.parse_message(mail(alert() + alert(124)))
    assert source == "linkedin" and len(items) == 2
    assert items[0]["application_url"].endswith("/123")
    assert items[0]["location"] == "Montréal" and "description" not in items[0]
    assert items[0]["salary"].startswith("CAD") and items[0]["language"] == "fr-CA"
    for domain, path in [("indeed.ca", "viewjob?jk="), ("glassdoor.com", "job-listing/dev?jl=")]:
        raw = mail("<html><script>Title: invented</script>" + "".join(
            f'<div><a href="https://www.{domain}/{path}{i}">Analyst {i}</a>'
            f'<div>Studio {i} · Montréal</div></div>' for i in range(3)) + "</html>", domain, "html")
        _, items = alerts.parse_message(raw)
        assert [x["title"] for x in items] == ["Analyst 0", "Analyst 1", "Analyst 2"]
        assert items[1]["company_name"] == "Studio 1" and items[1]["location"] == "Montréal"


def test_relevance_and_untrusted():
    assert not alerts.parse_message(mail(alert(), "linkedin.com.invalid"))[1]
    assert not alerts.parse_message(mail(alert(), subject="Sign-in confirmation"))[1]
    assert not alerts.parse_message(b"invalid")[1]
    for url in ("javascript:alert(1)", "https://127.0.0.1/job/x", "https://x@example.com/jobs/view/1",
                "https://localhost/job/1", "file:///local", "http://example.org/job/x"):
        assert not alerts.safe_url(url)
    _, items = alerts.parse_message(mail("Title: Developer\nURL: javascript:bad\nCompany: Test"))
    assert items == [{"title":"Developer", "company_name":"Test"}]


def test_incremental_bulk_and_privacy(db, configured, caplog):
    queries, fetched = [], []
    def handler(req):
        if req.url.host == "oauth2.googleapis.com":
            assert b"private-refresh" in req.content
            return http.Response(200, json={"access_token":"private-access", "scope":gmail.SCOPE})
        assert req.headers["authorization"] == "Bearer private-access"
        assert req.url.host == "gmail.googleapis.com" and req.method == "GET"
        if req.url.path.endswith("/profile"):
            return http.Response(200,json={"emailAddress":"private@example.invalid"})
        if req.url.path.endswith("/messages"):
            queries.append(req.url.params["q"])
            assert "newer_than:10d" in queries[-1]
            assert req.url.params.get_list("labelIds") == ["Label_a", "INBOX"]
            if "pageToken" not in req.url.params:
                return http.Response(200,json={"messages":[{"id":"a"}],"nextPageToken":"p"})
            return http.Response(200,json={"messages":[{"id":"b"}]})
        mid = req.url.path.split("/")[-1]
        fetched.append(mid)
        body = "".join(alert(i, True) for i in range(100)) if mid == "a" else alert(5)+alert(500)
        return http.Response(200,json={"id":mid,"raw":base64.urlsafe_b64encode(mail(body)).decode()})
    first = leads.sync(db, configured, http.MockTransport(handler))
    assert first == dict(new=101, imported=100, duplicates=1, errors=[])
    assert count(db, "jobs") == 100 and count(db, "agent_runs") == 0
    with db.connect() as conn:
        assert conn.scalar(text("SELECT salary_min FROM jobs LIMIT 1")) == 80000
    second = leads.sync(db, configured, http.MockTransport(handler))
    assert second["duplicates"] == 2 and fetched == ["a","b"]
    assert "after:" not in queries[0] and "after:" in queries[-1]
    status = leads.overview(db, configured)
    assert len(status["leads"]) == 1
    assert "private" not in str(status) + caplog.text
    assert count(db, "alert_messages") == 2


def test_manual_dashboard(db, configured, candidate, monkeypatch):
    leads.ingest_message(db, "account", "a", mail(alert()), leads.report())
    leads.ingest_message(db, "account", "a", mail(alert()), leads.report())
    assert count(db,"alert_leads") == 1 and not count(db,"jobs")
    with TestClient(app, headers={"X-Dashboard":"local"}) as c:
        assert 'id="discovery"' in c.get("/").text
        assert c.get("/assets/discovery.js").status_code == 200
        data = c.get("/api/discovery").json()
        assert data["connection"] == "authorized" and "message_id" not in str(data)
        path = "/api/discovery/1/"
        assert c.post(path+"enrich").status_code == 422
        assert c.post(path+"complete",json={"description":""}).status_code == 422
        result = c.post(path+"complete",json=dict(description="Full job",title="Developer",
                                                  company_name="Atelier",original_url=LINK))
        assert result.json() == {"job_id":1}
        assert not c.get("/api/discovery").json()["leads"]
        monkeypatch.setattr(app.state.settings, "gmail_enabled",False)
        assert c.post("/api/discovery/sync").status_code == 409
    assert count(db,"jobs") == 1 and count(db,"agent_runs") == 0


def permit(url=ENDPOINT):
    enrichment.PERMISSIONS.write_text(json.dumps({LINK:dict(host=url.split("/")[2],endpoint=url,
        permission="fixture permission", allowed=True, interval=1)}))


def test_enrichment(db, configured):
    leads.ingest_message(db,"acct","a",mail(alert()),leads.report())
    calls = []
    def handler(req):
        calls.append(req)
        assert str(req.url) == ENDPOINT and req.extensions["timeout"]["connect"] == 5
        assert "Authorization" not in req.headers
        return http.Response(200,json={"description":"<p>Build APIs</p>"})
    for target in [LINK,"https://www.indeed.com/jobs/1","https://glassdoor.ca/job/x","https://127.0.0.1/"]:
        permit(target)
        with pytest.raises(SourceFailure):
            enrichment.enrich(db,1,http.MockTransport(handler))
    assert not calls
    permit()
    assert enrichment.enrich(db,1,http.MockTransport(handler)) == 1
    with db.connect() as conn:
        assert conn.scalar(text("SELECT description FROM jobs")) == "Build APIs"


@pytest.mark.parametrize("code",[200,302,401,403,429])
def test_stop_on_block(db,configured,code):
    leads.ingest_message(db,"a","b",mail(alert()),leads.report())
    permit()
    calls = []
    def handler(req):
        calls.append(req)
        return http.Response(code,text="CAPTCHA",headers={"location":"https://other.invalid"})
    with pytest.raises(SourceFailure):
        enrichment.enrich(db,1,http.MockTransport(handler))
    assert len(calls)==1 and not count(db,"jobs")


def test_failed_auth(db,configured,caplog):
    stats = leads.sync(db,configured,http.MockTransport(lambda req:http.Response(400,text="private-message")))
    assert stats["errors"] == ["gmail:oauth_reconnect"]
    assert "private" not in str(stats)+caplog.text


def test_jsonld_employer_page(configured,db):
    leads.ingest_message(db,"acct","a",mail(alert()),leads.report())
    permit()
    rules = json.loads(enrichment.PERMISSIONS.read_bytes())
    rules[LINK]["format"] = "jsonld"
    enrichment.PERMISSIONS.write_text(json.dumps(rules))
    page = '<script type="application/ld+json">{"@type":"JobPosting","description":"<p>Build tools</p>"}</script>'
    assert enrichment.enrich(db,1,http.MockTransport(lambda req:http.Response(200,text=page))) == 1
    with db.connect() as conn:
        assert conn.scalar(text("SELECT description FROM jobs")) == "Build tools"


def test_desktop_flow(configured,monkeypatch,caplog):
    import hashlib
    from urllib.parse import urlsplit
    state = {}

    class Loopback:
        def __init__(self,address,callback):
            assert address == ("127.0.0.1",0)
            self.callback = callback
            self.server_port = 12345
        def __enter__(self):
            return self
        def __exit__(self,*args):
            pass
        def handle_request(self):
            import io
            handler = object.__new__(self.callback)
            handler.wfile = io.BytesIO()
            handler.send_response = handler.send_header = handler.end_headers = lambda *a: None
            handler.path = "/?code=private-code&state="+state["state"][0]
            handler.do_GET()

    def browser(url):
        state.update(parse_qs(urlsplit(url).query))
        assert state["scope"] == [gmail.SCOPE] and state["code_challenge_method"] == ["S256"]
        return True

    def exchange(req):
        values = parse_qs(req.content.decode())
        challenge = base64.urlsafe_b64encode(hashlib.sha256(values["code_verifier"][0].encode()).digest())
        assert state["code_challenge"] == [challenge.decode().rstrip("=")]
        return http.Response(200,json=dict(scope=gmail.SCOPE,refresh_token="private-new",access_token="temporary"))

    monkeypatch.setattr(gmail,"HTTPServer",Loopback)
    monkeypatch.setattr(gmail.webbrowser,"open",browser)
    monkeypatch.setattr(http,"HTTPTransport",lambda **kw:http.MockTransport(exchange))
    gmail.connect()
    assert json.loads((gmail.DIRECTORY/"token.json").read_bytes()) == {"refresh_token":"private-new"}
    assert "private" not in caplog.text


def test_plain_multiple_no_labels():
    content = "\n\n".join(f"Developer {i}\nCompany {i}\nMontréal\nView job: https://ca.indeed.com/viewjob?jk={i}"
                            for i in (1,2))
    _, jobs = alerts.parse_message(mail(content,"indeed.ca"))
    assert [j["title"] for j in jobs] == ["Developer 1","Developer 2"]


@pytest.mark.parametrize("domain", ["linkedin.com", "indeed.ca", "glassdoor.ca"])
@pytest.mark.parametrize("fr", [True, False])
def test_bilingual_excerpts(db, configured, domain, fr):
    body = ("Poste: Analyste\nEntreprise: Atelier\nDescription complète: Bref aperçu\nLien: "
            if fr else "Title: Analyst\nCompany: Atelier\nFull description: Short preview\nURL: ")
    url = f"https://www.{domain}/jobs/123"
    body += url + "\n" + ("Postuler" if fr else "Apply") + ": " + ENDPOINT
    raw = mail(body, domain, subject="Offres d’emploi" if fr else "New jobs")
    leads.ingest_message(db, "acct", "a", raw, leads.report())
    item, = leads.overview(db, configured)["leads"]
    assert item["source"] == domain.split(".")[0]
    assert item["listing_kind"] == "board" and item["application_kind"] == "external_unverified"
    assert item["fields"]["original_url"] == url and item["fields"]["application_url"] == ENDPOINT
    assert item["fields"]["snippet"] == ("Bref aperçu" if fr else "Short preview")
    assert set(item["missing"]) == {"description", "salary", "language", "location"}
    assert not count(db, "jobs")


def test_preview_only_ids(db, configured, candidate, monkeypatch, caplog):
    account = gmail.digest("private@example.invalid")
    leads.ingest_message(db, account, "a", mail(alert()), leads.report())
    def respond(req):
        if req.url.host == "oauth2.googleapis.com":
            return http.Response(200, json={"access_token": "private"})
        if req.url.path.endswith("/profile"):
            return http.Response(200, json={"emailAddress": "private@example.invalid"})
        assert req.url.path.endswith("/messages")
        params = req.url.params
        assert params["fields"] == "messages/id,nextPageToken" and "labelIds" not in params
        q = params["q"]
        assert "newer_than:60d" in q
        n = 2 if "subject:" in q else 3 if "from:" in q else 4
        return http.Response(200, json={"messages": [{"id": x} for x in "abcd"[:n]]})
    monkeypatch.setattr(gmail.http, "HTTPTransport", lambda **kw: http.MockTransport(respond))
    with TestClient(app, headers={"X-Dashboard": "local"}) as c:
        result = c.post("/api/discovery/preview", json={"query":"newer_than:60d", "labels":""})
        assert result.json() == dict(query=4, senders=3, subjects=2, incremental=2, seen=1)
        assert app.state.settings.gmail_query == "newer_than:10d"
        assert "private" not in result.text + caplog.text
    assert count(db, "alert_messages") == 1 and not count(db, "alert_sync")


def test_sync_stage_counts(db, configured):
    messages = dict(a=mail("Unknown template"), b=mail(alert(), "example.org"),
                    c=mail(alert() + alert(124, True)), d=None)
    def respond(req):
        if req.url.host == "oauth2.googleapis.com":
            return http.Response(200, json={"access_token": "private"})
        if req.url.path.endswith("/profile"):
            return http.Response(200, json={"emailAddress": "private@example.invalid"})
        mid = req.url.path.split("/")[-1]
        if mid == "messages":
            return http.Response(200, json={"messages":[{"id": k} for k in messages]})
        raw = base64.urlsafe_b64encode(messages[mid]).decode() if messages[mid] else "!!!"
        return http.Response(200, json=dict(id=mid, raw=raw))
    leads.sync(db, configured, http.MockTransport(respond))
    result = leads.overview(db, configured)["report"]
    assert result["stages"] == dict(matched=4, seen=0, fetched=3, rejected=1, unsupported=1,
                                    malformed=1, listings=2, incomplete=1)
    assert result["imported"] == 1
    leads.sync(db, configured, http.MockTransport(respond))
    assert leads.overview(db, configured)["report"]["stages"]["seen"] == 2



@pytest.mark.parametrize("cutoff", [0, 1, 2])
def test_preview_zero_stage(db, configured, cutoff):
    queries = []
    def respond(req):
        if req.url.host == "oauth2.googleapis.com":
            return http.Response(200, json={"access_token": "private"})
        if req.url.path.endswith("/profile"):
            return http.Response(200, json={"emailAddress": "private@example.invalid"})
        assert req.url.path.endswith("/messages")
        queries.append(req.url.params["q"])
        return http.Response(200, json={"messages":[{"id":"a"}]} if len(queries) <= cutoff else {})
    result = leads.preview(db, configured, http.MockTransport(respond))
    assert len(queries) == cutoff + 1
    assert [result[k] for k in ("query", "senders", "subjects", "incremental", "seen")] == (
        [1] * cutoff + [0] * (5 - cutoff))


@pytest.mark.parametrize("mode", ["empty", "recover", "later_page", "profile", "body"])
def test_gmail_no_content(db, configured, mode):
    calls = []
    def respond(req):
        if req.url.host == "oauth2.googleapis.com":
            return http.Response(200, json={"access_token": "private"})
        if req.url.path.endswith("/profile"):
            if mode == "profile":
                return http.Response(204)
            return http.Response(200, json={"emailAddress": "private@example.invalid"})
        if req.url.path.endswith("/messages"):
            calls.append(req.url.params["fields"])
            if mode == "later_page" and "pageToken" not in req.url.params:
                return http.Response(200, json={"nextPageToken": "p"})
            if mode == "body" or (mode == "recover" and "resultSizeEstimate" in calls[-1]):
                return http.Response(200, json={"messages": [{"id":"a"}], "resultSizeEstimate": 5})
            return http.Response(204)
        assert mode == "recover" or mode == "body"
        if mode == "body":
            return http.Response(204)
        return http.Response(200, json={"id":"a","raw":base64.urlsafe_b64encode(mail(alert())).decode()})

    if mode in {"empty", "recover"}:
        preview = leads.preview(db, configured, http.MockTransport(respond))
        assert preview["incremental"] == int(mode == "recover")
        assert bool(preview.get("no_content")) == (mode == "empty")
        calls.clear()
    result = leads.sync(db, configured, http.MockTransport(respond))
    with db.connect() as conn:
        checkpoint = conn.scalar(text("SELECT checkpoint FROM alert_sync"))
    assert bool(checkpoint) == (mode == "recover")
    assert count(db, "alert_messages") == int(mode == "recover")
    if mode in {"empty", "recover"}:
        assert len(calls) == 2 and not result["errors"]
        assert bool(leads.overview(db, configured)["report"]["stages"].get("no_content")) == (mode == "empty")
    else:
        assert result["errors"] == ["gmail:gmail_http_204"]
