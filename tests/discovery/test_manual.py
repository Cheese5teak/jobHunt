from datetime import UTC, datetime, timedelta
import json

import pytest
from sqlalchemy import text

from app.discovery.cli import main
from app.discovery.identity import canonicalize
from app.discovery.normalization import normalize
from app.discovery.schemas import RawJobPosting
from app.discovery.service import import_records


def rows(db, table="jobs"):
    with db.connect() as conn:
        return conn.execute(text(f"SELECT * FROM {table} ORDER BY id")).mappings().all()


def test_batch(db, posting, tmp_path, capsys, caplog, monkeypatch):
    monkeypatch.setattr("app.settings.load_candidate", lambda *_: pytest.fail("candidate access"))
    path = tmp_path / "jobs.json"
    english = dict(posting, title="Developer", description="Build software.", language="English",
                   original_url="https://example.invalid/B", external_id=None)
    data = [dict(posting, language="fr", posted_at="2026-12-01"), english,
            {"description": "PRIVATE", "secret_key": "secret"}, None]
    path.write_text(json.dumps(data))
    args = ["import-json", "--file", str(path)]
    assert main(args) == 1
    out = capsys.readouterr().out
    for value in ("PRIVATE", "secret", "Tester", "secret_key"):
        assert value not in out + caplog.text
    report = json.loads(out)
    assert report["received"] == 4 and report["created"] == report["invalid"] == 2
    assert report["records"][2]["index"] == 2
    assert "company_name" in report["records"][2]["fields"]
    fr, en = rows(db)
    assert fr["locale"] == "fr-CA" and en["locale"] == "en-CA"
    assert fr["posted_at"] == "2026-12-01" and fr["description"] == "Écrire du code.\nTester."
    assert all(en[k] is None for k in ("external_id", "location", "posted_at", "salary_min", "currency"))
    assert len(rows(db, "companies")) == 1
    assert main(["list-jobs", "--limit", "1"]) == 0
    assert len(json.loads(capsys.readouterr().out)) == 1


def test_text(db, posting, tmp_path, capsys):
    body, meta = tmp_path / "body", tmp_path / "meta"
    description = posting.pop("description") + "<script>untrusted</script>"
    body.write_bytes(description.encode())
    meta.write_text(json.dumps(posting))
    args = ["import-text", "--file", str(body), "--metadata", str(meta)]
    assert main(args) == 0
    assert json.loads(rows(db, "job_observations")[0]["raw_json"])["description"] == description
    assert rows(db)[0]["description"].endswith("</script>")
    body.write_text("  \n")
    assert main(args) == 1
    meta.write_text("{}")
    assert main(args) == 1
    assert "untrusted" not in capsys.readouterr().out


@pytest.mark.parametrize("payload,error", [("[{},", "invalid_json"), ("[{},{}]", "record_limit"),
                                           (" " * 100, "file_limit")])
def test_fatal(db, tmp_path, capsys, monkeypatch, payload, error):
    monkeypatch.setenv("DISCOVERY_MAX_RECORDS", "1")
    monkeypatch.setenv("DISCOVERY_MAX_BYTES", "20")
    path = tmp_path / "bad"
    path.write_text(payload)
    assert main(["import-json", "--file", str(path)]) == 2
    assert json.loads(capsys.readouterr().out)["failures"] == [error]
    assert not rows(db) and not rows(db, "companies")


@pytest.mark.parametrize("bad", [
    dict(title=" "), dict(description=""), dict(description_format="html", description="<script>x</script>"),
    dict(original_url="https://user:pass@example.invalid"), dict(original_url="ftp://example.invalid"),
    dict(original_url="https://a.invalid:bad/"), dict(original_url="https://x.invalid/a b"),
    dict(salary_min=30, salary_max=20), dict(salary_min=-1), dict(posted_at="2026-02-29"),
])
def test_invalid(db, posting, bad):
    assert import_records(db, [posting | bad]).summary()["invalid"] == 1
    assert not rows(db, "companies") and not rows(db, "job_observations")


@pytest.mark.parametrize("a,b", [("permanent", "Emploi permanent"), ("temporary", "temporaire"),
                                  ("contract", "Contrat")])
def test_normalization(posting, a, b):
    def norm(**kw):
        return normalize(RawJobPosting(**posting, **kw))
    fr = norm(employment_type=b, work_arrangement="Hybride", location="Montréal, Québec")
    en = norm(employment_type=a, work_arrangement="Hybrid", location="Montreal, Quebec")
    assert fr == en and fr.fields["employment_type"] == a
    assert fr.fields["locale"] is None and fr.fields["salary_min"] is None
    assert norm(location="Greater Montreal") == norm(location="Grand Montréal")
    other = norm(location="remote", employment_type="full-time")
    assert other.fields["work_arrangement"] == "remote" and other.fields["location"] is None
    assert other.fields["working_hours"] == "full-time" and other.fields["employment_type"] is None
    assert fr.canonical_url == "https://example.invalid/Jobs/A?id=1#open"
    for url in ("http://x.invalid/A/", "https://x.invalid/%41?job=123#J"):
        assert canonicalize(url) == url


def test_salary_and_html(db, posting):
    item = dict(posting, salary_min=21.25, salary_currency="usd", salary_period="hour",
                description_format="html", description="<p>A &amp; B</p><script>secret</script>")
    assert import_records(db, [item]).summary()["created"] == 1
    job = rows(db)[0]
    assert job["description"] == "A & B"
    assert (job["salary_min"], job["salary_period"], job["currency"]) == (21.25, "hour", "USD")
    import_records(db, [dict(item, salary_currency=None)])
    assert rows(db)[0]["currency"] is None
    assert json.loads(rows(db, "job_observations")[-1]["raw_json"])["salary_min"] == 21.25


def test_replay_and_dry_run(db, posting):
    t = datetime(2026, 1, 1, tzinfo=UTC)
    def run(items, days=0, dry=False):
        return import_records(db, items, clock=lambda: t + timedelta(days=days), dry_run=dry).summary()
    assert run([posting, posting], dry=True)["unchanged"] == 1
    assert not rows(db) and not rows(db, "companies")
    assert run([posting])["created"] == 1
    initial = rows(db)[0]
    assert run([posting, posting], 3)["unchanged"] == 2
    assert run([posting], 2)["unchanged"] == 1
    current = rows(db)[0]
    assert current["last_seen_at"] == (t + timedelta(days=3)).isoformat()
    assert current["modified_at"] == initial["modified_at"]
    assert len(rows(db, "job_observations")) == 1
    change = dict(posting, description="Updated", original_url="https://example.invalid/new")
    assert run([change], 4, True)["updated"] == 1
    assert rows(db)[0] == current
    assert run([change], 4)["updated"] == 1
    updated = rows(db)[0]
    assert updated["discovered_at"] == initial["discovered_at"]
    assert updated["id"] == initial["id"] and updated["content_hash"] != initial["content_hash"]
    assert {r["original_url"] for r in rows(db, "job_observations")} == {
        posting["original_url"], change["original_url"]}
    assert run([dict(change, external_id=None)], 5)["unchanged"] == 1


def test_identities(db, posting):
    other = dict(posting, source="board:beta", original_url="https://example.invalid/b")
    third = dict(posting, external_id="C", original_url="https://example.invalid/c")
    report = import_records(db, [posting, other, third]).summary()
    assert report["created"] == 3 and report["potential_duplicates"] == 2
    before = rows(db)
    assert import_records(db, [dict(posting, original_url=third["original_url"])]).summary()["identity_conflict"] == 1
    assert rows(db) == before and len(rows(db, "job_observations")) == 3
    alias = dict(posting, source="another", external_id="Y")
    assert import_records(db, [alias]).summary()["unchanged"] == 1
    conflict = dict(alias, description="Disputed", original_url="https://example.invalid/y")
    assert import_records(db, [conflict]).summary()["revision_conflict"] == 1
    assert rows(db)[0]["description"] == before[0]["description"]
    assert len(rows(db, "job_observations")) == 5


def test_older(db, posting):
    new = dict(posting, updated_at="2026-12-02")
    old = dict(posting, updated_at="2026-12-01", title="Older")
    report = import_records(db, [new, old])
    assert report.records[1].category == "older_revision"
    assert rows(db)[0]["title"] == "Développeur"
    assert len(rows(db, "job_observations")) == 2


def test_rollback(db, posting):
    with db.begin() as conn:
        conn.exec_driver_sql("""CREATE TRIGGER reject BEFORE INSERT ON job_observations
            WHEN NEW.source='bad' BEGIN SELECT RAISE(ABORT,'private'); END""")
    bad = dict(posting, source="bad", company_name="Other")
    report = import_records(db, [bad, posting]).summary()
    assert report["database_error"] == report["created"] == 1
    assert "private" not in str(report)
    assert len(rows(db, "companies")) == len(rows(db, "job_observations")) == 1


def test_identity_enrichment_and_collision(db, posting):
    first = dict(posting, external_id=None)
    variant = dict(posting, original_url=posting["original_url"].replace("secret", "other"))
    collision = dict(posting, company_name="Other", original_url="https://other.invalid/A")
    report = import_records(db, [first, variant, collision]).summary()
    assert report["created"] == report["unchanged"] == report["identity_conflict"] == 1
    assert rows(db)[0]["external_id"] == "A"
    assert len(rows(db, "job_observations")) == 2
    assert len(rows(db, "companies")) == 1


def test_json_object_without_source(db, posting, tmp_path, capsys):
    posting.pop("source")
    posting.pop("external_id")
    path = tmp_path / "one.json"
    path.write_text(json.dumps(posting))
    args = ["import-json", "--file", str(path)]
    assert main(args + ["--dry-run"]) == 0
    assert json.loads(capsys.readouterr().out)["dry_run"]
    assert not rows(db)
    assert main(args) == main(args) == 0
    job, = rows(db)
    assert job["source"] == "manual" and job["external_id"] is None


def test_revision_order(db, posting):
    initial = dict(posting, posted_at="2026-11-30")
    changed = dict(initial, updated_at="2026-12-01T09:00:00-05:00", title="Updated")
    stale = dict(changed, updated_at="2026-12-01T13:30:00Z", title="Old")
    report = import_records(db, [initial, changed, stale])
    assert [r.outcome for r in report.records] == ["created", "updated", "revision_conflict"]
    assert rows(db)[0]["title"] == "Updated"
