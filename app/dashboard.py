"""Local dashboard. All evaluation and document actions use the existing mock workflows."""

from datetime import date
import json
from pathlib import Path
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel, Field
from sqlalchemy import text

from app import cv, documents, preparation
from app.preparation import package, record, tracking
from app.discovery import enrichment, leads
from app.discovery.base import SourceFailure
from app.discovery.service import import_records
from app.evaluation import repository
from app.evaluation.service import evaluate

WEB = Path(__file__).with_name("web")
router = APIRouter()
NEXT = {
    "discovered": ["manual_review", "archive"],
    "evaluated": ["qualified", "manual_review", "archive"],
    "qualified": ["manual_review", "archive"],
    "manual_review": ["qualified", "archive"],
    "archive": ["manual_review"],
    "draft": ["pending_review", "archive"],
    "pending_review": ["approved", "draft", "archive"],
    "approved": ["submitted", "draft", "archive"],
    "submitted": ["interview", "rejected", "closed", "offer"],
    "interview": ["offer", "rejected", "closed"],
    "offer": ["accepted", "declined", "closed"],
    "accepted": [], "declined": [], "rejected": [], "closed": [],
}
PRE_SUBMISSION = {"discovered", "evaluated", "manual_review", "qualified", "draft",
                  "pending_review", "approved"}


@router.get("/")
def home():
    return FileResponse(WEB / "index.html")


@router.get("/api/jobs")
def jobs(request: Request):
    with request.app.state.engine.connect() as conn:
        rows = [dict(row) for row in conn.execute(text("""
            SELECT j.id,j.title,j.location,j.locale,c.name AS company,e.score,
                   coalesce(a.state, CASE WHEN e.id IS NULL THEN 'discovered' ELSE 'evaluated' END) AS state,
                   a.submitted_at,a.due_date,a.document_ids,e.id AS evaluation_id,e.evaluation_status
            FROM jobs j JOIN companies c ON j.company_id=c.id
            LEFT JOIN applications a ON j.id=a.job_id
            LEFT JOIN evaluations e ON e.id=(SELECT max(id) FROM evaluations
                WHERE job_id=j.id AND content_hash=j.content_hash AND mode='mock')
            ORDER BY j.id DESC
        """)).mappings()]
    for row in rows:
        if row["state"] in {"pending_review", "approved"}:
            pkg = package(row["id"])
            if (not pkg or row["evaluation_status"] != "validated" or pkg["evaluation_id"] != row["evaluation_id"]
                    or row["document_ids"] != json.dumps(pkg["version"])):
                row["state"] = "draft"
        row.pop("document_ids")
    return rows


@router.post("/api/jobs")
def add(request: Request, posting: dict, prepare: bool = False):
    item = import_records(request.app.state.engine, [posting]).records[0]
    if item.outcome not in {"created", "updated", "unchanged"}:
        raise HTTPException(422, item.outcome)
    if prepare:
        return after_import(request, item.model_dump(), [item.job_id])
    return item


def current(conn, job_id):
    return conn.execute(text("""
        SELECT e.id,e.score,e.decision,e.flags,e.ratings,e.evaluation_status,e.evidence
        FROM evaluations e JOIN jobs j ON j.id=e.job_id AND e.content_hash=j.content_hash
        WHERE e.job_id=:id AND e.mode='mock' ORDER BY e.id DESC LIMIT 1
    """), {"id": job_id}).mappings().first()


def valid_package(pkg, evaluation):
    return bool(pkg and evaluation and evaluation["evaluation_status"] == "validated"
                and pkg["evaluation_id"] == evaluation["id"])


@router.get("/api/jobs/{job_id}")
def detail(request: Request, job_id: int):
    engine = request.app.state.engine
    job = repository.posting(engine, job_id)
    pkg = package(job_id)
    with engine.connect() as conn:
        track = tracking(conn, job_id)
        row = current(conn, job_id)
        if conn.scalar(text("SELECT version_num FROM alembic_version")) in {"0005", "0006"}:
            fields = conn.scalar(text("SELECT fields FROM alert_leads WHERE job_id=:id ORDER BY id DESC LIMIT 1"),
                                 {"id": job_id})
            if fields:
                lead = json.loads(fields)
                job.update(application_url=lead.get("application_url"), salary_text=lead.get("salary"))
        events = [dict(e) for e in conn.execute(text("""
            SELECT new_state,timestamp FROM application_events e JOIN applications a
            ON e.application_id=a.id WHERE a.job_id=:id ORDER BY e.id DESC
        """), {"id": job_id}).mappings()]
    if track["state"] == "discovered" and row:
        track["state"] = "evaluated"
    if track["state"] in {"pending_review", "approved"} and (
            not valid_package(pkg, row) or track["document_ids"] != json.dumps(pkg["version"])):
        track["state"] = "draft"
    track.pop("document_ids")
    evaluation = None
    if row:
        decoder = json.loads(row["evidence"]).get("decoder", {})
        evaluation = dict(score=row["score"], decision=row["decision"], flags=json.loads(row["flags"]),
                          status=row["evaluation_status"], ratings=json.loads(row["ratings"]),
                          requirements=decoder.get("requirements", []))
    if pkg:
        pkg["current"] = valid_package(pkg, row)
    fields = ("id", "company", "title", "source_url", "description", "location", "locale",
              "work_arrangement", "employment_type", "salary_min", "salary_max", "currency", "salary_period",
              "application_url", "salary_text", "source", "discovered_at")
    return dict(job={k: job.get(k) for k in fields}, evaluation=evaluation, package=pkg,
                tracking=track, events=events, transitions=NEXT[track["state"]])


@router.post("/api/jobs/{job_id}/evaluate")
def analyze(request: Request, job_id: int):
    app = request.app.state
    result = evaluate(app.engine, app.settings, job_id)
    with app.engine.begin() as conn:
        conn.exec_driver_sql("BEGIN IMMEDIATE")
        if tracking(conn, job_id)["state"] == "discovered":
            record(conn, job_id, "discovered", "evaluated")
    return result


@router.post("/api/jobs/{job_id}/generate")
def generate(request: Request, job_id: int):
    app = request.app.state
    with app.engine.connect() as conn:
        if tracking(conn, job_id)["state"] not in PRE_SUBMISSION:
            raise HTTPException(409, "locked")
    documents.generate(app.engine, app.settings, job_id)
    pkg = package(job_id)
    with app.engine.begin() as conn:
        conn.exec_driver_sql("BEGIN IMMEDIATE")
        track = tracking(conn, job_id)
        if track["state"] in PRE_SUBMISSION and track["document_ids"] != json.dumps(pkg["version"]):
            record(conn, job_id, track["state"], "draft", pkg["version"])
    return {"ok": True}


class Edit(BaseModel):
    version: str
    body: str = Field(min_length=1, max_length=100000)


@router.put("/api/jobs/{job_id}/files/{name}")
def edit(request: Request, job_id: int, name: str, change: Edit):
    with request.app.state.engine.begin() as conn:
        conn.exec_driver_sql("BEGIN IMMEDIATE")
        pkg = package(job_id)
        track = tracking(conn, job_id)
        if (not pkg or name not in documents.FILES or change.version != pkg["version"]
                or track["state"] not in PRE_SUBMISSION or not valid_package(pkg, current(conn, job_id))):
            raise HTTPException(409, "locked")
        body = change.body.strip().removeprefix(documents.NOTICE).strip()
        if not body or (name.startswith("letter") and len(body.split()) >= 160):
            raise HTTPException(422, "length")
        path = Path(documents.show(job_id)["folder"]) / name
        tmp = path.with_suffix("." + uuid4().hex)
        try:
            tmp.write_text(documents.NOTICE + "\n\n" + body + "\n", encoding="utf-8")
            tmp.replace(path)
        finally:
            tmp.unlink(missing_ok=True)
        record(conn, job_id, track["state"], "draft", package(job_id)["version"])
    return {"ok": True}


@router.get("/api/jobs/{job_id}/files/{name}")
def download(job_id: int, name: str):
    pkg = package(job_id)
    if not pkg or name not in documents.FILES:
        raise HTTPException(404, "missing")
    return Response(pkg["files"][name], media_type="text/plain",
                    headers={"Content-Disposition": f'attachment; filename="{name}"'})


class Update(BaseModel):
    state: str
    version: str | None = None
    confirmed: bool = Field(default=False, strict=True)
    next_action: str | None = Field(default=None, max_length=300)
    due_date: date | None = None


@router.post("/api/jobs/{job_id}/tracking")
def update(request: Request, job_id: int, change: Update):
    engine = request.app.state.engine
    repository.posting(engine, job_id)
    with engine.begin() as conn:
        conn.exec_driver_sql("BEGIN IMMEDIATE")
        track = tracking(conn, job_id)
        evaluation = current(conn, job_id)
        old, new = track["state"], change.state
        if old == "discovered" and evaluation:
            old = "evaluated"
        pkg = package(job_id)
        version = pkg["version"] if pkg else None
        if old in {"approved", "pending_review"} and (
                not valid_package(pkg, evaluation) or track["document_ids"] != json.dumps(version)):
            old = "draft"
        if new != old and new not in NEXT[old]:
            raise HTTPException(409, "transition")
        if new in {"approved", "pending_review", "submitted"} and new != old:
            if not valid_package(pkg, evaluation) or version != change.version:
                raise HTTPException(409, "stale")
            if new in {"approved", "submitted"} and not change.confirmed:
                raise HTTPException(409, "confirmation")
        if track.get("submitted_at"):
            version = json.loads(track["document_ids"]) if track["document_ids"] else None
        record(conn, job_id, old, new, version)
        conn.execute(text("UPDATE applications SET next_action=:action,due_date=:due WHERE job_id=:id"),
                     dict(action=change.next_action, due=change.due_date, id=job_id))
    return {"ok": True}


@router.get("/api/discovery")
def discovery_status(request: Request):
    state = request.app.state
    return leads.overview(state.engine, state.settings)


class Filters(BaseModel):
    query: str | None = Field(default=None, max_length=1024)
    labels: str | None = Field(default=None, max_length=500)

    def apply(self, settings):
        changes = {}
        if self.query and self.query.strip():
            changes["gmail_query"] = self.query.strip()
        if self.labels is not None:
            changes["gmail_label_ids"] = self.labels.strip()
        return settings.model_copy(update=changes)


@router.post("/api/discovery/preview")
def preview_alerts(request: Request, filters: Filters):
    state = request.app.state
    try:
        return leads.preview(state.engine, filters.apply(state.settings))
    except SourceFailure as exc:
        raise HTTPException(409, exc.category) from None


@router.post("/api/discovery/sync")
def discover_alerts(request: Request, prepare: bool = False, filters: Filters | None = None):
    state = request.app.state
    try:
        imported = []
        settings = filters.apply(state.settings) if filters else state.settings
        result = leads.sync(state.engine, settings, imported_ids=imported)
        return after_import(request, result, imported) if prepare else result
    except SourceFailure as exc:
        raise HTTPException(409, exc.category) from None


class Completion(BaseModel):
    title: str = Field(min_length=1, max_length=480)
    company_name: str = Field(min_length=1, max_length=512)
    original_url: str
    application_url: str | None = None
    language: str | None = None
    location: str | None = None
    salary: str | None = None
    description: str = Field(min_length=1, max_length=200000)


@router.post("/api/discovery/{lead_id}/complete")
def complete_alert(request: Request, lead_id: int, changes: Completion, prepare: bool = False):
    try:
        job = leads.promote(request.app.state.engine, lead_id, changes.model_dump(exclude_none=True), leads.report())
        return after_import(request, {"job_id": job}, [job]) if prepare else {"job_id": job}
    except SourceFailure as exc:
        raise HTTPException(422, exc.category) from None


@router.post("/api/discovery/{lead_id}/enrich")
def enrich_alert(request: Request, lead_id: int, prepare: bool = False):
    try:
        job = enrichment.enrich(request.app.state.engine, lead_id)
        return after_import(request, {"job_id": job}, [job]) if prepare else {"job_id": job}
    except SourceFailure as exc:
        raise HTTPException(422, exc.category) from None


def after_import(request, response, ids):
    state = request.app.state
    if ids:
        response["preparation"] = preparation.process(state.engine, state.settings, ids=ids, limit=len(ids))
    return response


class Batch(BaseModel):
    ids: list[int] | None = Field(default=None, max_length=500)
    limit: int = Field(default=100, ge=1, le=500)
    retry: bool = False
    include_stretch: bool = False


@router.get("/api/preparation")
def review_queue(request: Request):
    state = request.app.state
    return preparation.queue(state.engine, state.settings)


@router.post("/api/preparation")
def prepare_batch(request: Request, batch: Batch):
    state = request.app.state
    return preparation.process(state.engine, state.settings, **batch.model_dump())


@router.put("/api/preparation/cv/{locale}")
async def register_cv(request: Request, locale: str):
    if locale not in cv.LOCALES or request.headers.get("content-type") != "application/pdf":
        raise HTTPException(422, "invalid_pdf")
    data = bytearray()
    async for chunk in request.stream():
        if len(data) + len(chunk) > cv.LIMIT:
            raise HTTPException(413, "invalid_pdf")
        data.extend(chunk)
    try:
        cv.register(locale, data)
    except ValueError:
        raise HTTPException(422, "invalid_pdf") from None
    return {"ok": True}


@router.get("/api/preparation/cv/{locale}")
def download_cv(locale: str):
    if locale not in cv.LOCALES or not cv.fingerprint(locale):
        raise HTTPException(404, "missing_cv")
    return FileResponse(cv.path(locale), media_type="application/pdf", filename=f"CV-{locale}.pdf")
