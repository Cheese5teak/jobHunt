"""One isolated practice window. Never navigates to a posting or employer site."""

from hashlib import sha256
import json
from threading import Event, Lock, Thread

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import text

from app import application_form as form, cv, preparation
from app.discovery.identity import digest
from app.settings import load_candidate

router = APIRouter(prefix="/api/assist")
LOCK = Lock()
ACTIVE = {}


class Confirmed(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    confirmed: bool
    answers: dict[str, str] = Field(max_length=12)


@router.put("/answers")
def register(values: Confirmed):
    if not values.confirmed:
        raise HTTPException(422, "confirmation_required")
    with LOCK:
        if ACTIVE:
            raise HTTPException(409, "already_open")
        form.save_answers(values.answers)
    return {"ok": True}


def details(state, job_id, *, worker=False):
    _, cvs, items = preparation.snapshot(state.engine, state.settings, {job_id})
    if not items or not items[0]["letters"]:
        raise HTTPException(409, "prepare_first")
    item = items[0]
    pkg = preparation.package(job_id, cvs)
    if not pkg or pkg["evaluation_id"] != item["evaluation_id"]:
        raise HTTPException(409, "stale")
    values = form.answers()
    profile, _ = load_candidate(state.settings)
    if profile.verification_status == "verified":
        values.setdefault("name", profile.name)
    locale = pkg["primary"]
    version = digest([pkg["version"], values, locale, pkg["cv"]])
    session = item.get("assistant", {})
    if session.get("version") != version:
        session = dict(status="prepared", completed=[], unresolved=[])
    if job_id not in ACTIVE and session["status"] in {"opened", "partial", "input"}:
        session = dict(session, status="interrupted")
    return dict(job_id=job_id, company=item["company"], title=item["title"], locale=locale,
                **({"cv_hash": cvs[pkg["cv"]]} if worker else {}),
                destination=form.DESTINATION + locale, version=version, mode="synthetic",
                cv=pkg["cv"], has_cv=pkg["cv_available"], answers=values, active=job_id in ACTIVE,
                labels=form.LABELS, options=form.OPTIONS, session=session,
                letter=pkg["files"][f"letter-{locale}.txt"])


@router.get("/{job_id}")
def inspect(request: Request, job_id: int):
    return details(request.app.state, job_id)


def progress(engine, info, status, completed=(), unresolved=()):
    result = dict(status=status, version=info["version"], completed=list(completed), unresolved=list(unresolved))
    with engine.begin() as conn:
        saved = conn.execute(text("""
            UPDATE applications SET preparation=json_set(preparation,'$.assistant',json(:data))
            WHERE job_id=:job AND submitted_at IS NULL AND state IN ('draft','pending_review','approved')
            AND json_extract(preparation,'$.letters')=1
        """), dict(job=info["job_id"], data=json.dumps(result)))
        if not saved.rowcount:
            raise HTTPException(409, "stale")
    return result


def practice(engine, info, stop, opened):
    job_id = info["job_id"]
    filled, missing = [], []
    try:
        from playwright.sync_api import sync_playwright
        values = dict(info["answers"], letter=info["letter"])
        if info["has_cv"]:
            path = cv.path(info["cv"])
            with path.open("rb") as file:
                content = file.read(cv.LIMIT + 1)
            if sha256(content).hexdigest() != info["cv_hash"]:
                raise ValueError("cv_changed")
            cv.validate(content)
            values["cv"] = dict(name=path.name, mimeType="application/pdf", buffer=content)
        with sync_playwright() as pw:
            browser = pw.chromium.launch(channel="msedge", headless=False)
            try:
                context = browser.new_context(java_script_enabled=False, service_workers="block",
                                              accept_downloads=False, offline=True)
                page, filled, missing = form.open_local(context, info["destination"], info["locale"],
                                                       info["title"], info["company"], values)
                with LOCK:
                    if stop.is_set():
                        return
                    progress(engine, info, "input" if missing else "partial", filled, missing)
                opened.set()
                while not stop.is_set() and not page.is_closed():
                    page.wait_for_timeout(300)
                with LOCK:
                    if not stop.is_set():
                        progress(engine, info, "interrupted", filled, missing)
            finally:
                browser.close()
    except Exception:
        with LOCK:
            if not stop.is_set():
                try:
                    progress(engine, info, "interrupted" if opened.is_set() else "blocked", filled, missing)
                except HTTPException:
                    pass  # Tracking changed while the practice window was open.
    finally:
        with LOCK:
            ACTIVE.pop(job_id, None)
        opened.set()


class Action(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    version: str
    confirmed: bool = False


@router.post("/{job_id}/open")
def start(request: Request, job_id: int, change: Action):
    state = request.app.state
    with LOCK:
        info = details(state, job_id, worker=True)
        if not change.confirmed or change.version != info["version"]:
            raise HTTPException(409, "review_required")
        if ACTIVE:
            raise HTTPException(409, "already_open")
        if info["session"]["status"] == "handoff":
            raise HTTPException(409, "already_reviewed")
        stop, opened = Event(), Event()
        progress(state.engine, info, "opened")
        ACTIVE[job_id] = stop
        Thread(target=practice, args=(state.engine, info, stop, opened), daemon=True).start()
    opened.wait(timeout=12)
    return details(state, job_id)


@router.post("/{job_id}/finish")
def finish(request: Request, job_id: int, change: Action):
    state = request.app.state
    with LOCK:
        info = details(state, job_id)
        session = info["session"]
        if info["version"] != change.version or session["status"] == "handoff":
            raise HTTPException(409, "stale")
        if change.confirmed and (not info["active"] or session["status"] not in {"input", "partial"}):
            raise HTTPException(409, "review_required")
        result = progress(state.engine, info, "handoff" if change.confirmed else "skipped",
                          session["completed"], session["unresolved"])
        if job_id in ACTIVE:
            ACTIVE[job_id].set()
        return result
