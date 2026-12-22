from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy.exc import SQLAlchemyError

from app.ai.errors import AIError
from app import assistance
from app.dashboard import WEB, router
from app.database import create_db_engine
from app.evaluation.repository import EvaluationError
from app.settings import CandidateConfigError, Settings, load_candidate


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = Settings()
    load_candidate(settings)
    app.state.settings = settings
    app.state.engine = create_db_engine(settings)
    try:
        yield
    finally:
        app.state.engine.dispose()


app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)


app.include_router(router)
app.include_router(assistance.router)
app.mount("/assets", StaticFiles(directory=WEB), name="assets")


@app.middleware("http")
async def local_only(request: Request, call_next):
    testing = request.client and request.client.host == "testclient" and request.url.hostname == "testserver"
    if not testing and request.url.hostname not in {"127.0.0.1", "localhost", "::1"}:
        return JSONResponse({"detail": "host"}, 403)
    if request.method not in {"GET", "HEAD"} and (
        request.headers.get("x-dashboard") != "local"
        or request.headers.get("origin", str(request.base_url).rstrip("/")) != str(request.base_url).rstrip("/")
    ):
        return JSONResponse({"detail": "origin"}, 403)
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-store"
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'; object-src 'none'")
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response


@app.exception_handler(RequestValidationError)
@app.exception_handler(CandidateConfigError)
@app.exception_handler(EvaluationError)
@app.exception_handler(SQLAlchemyError)
@app.exception_handler(AIError)
@app.exception_handler(OSError)
@app.exception_handler(ValueError)
async def safe_error(request: Request, exc: Exception):
    code = str(exc) if isinstance(exc, EvaluationError) else "invalid_or_unavailable"
    return JSONResponse({"detail": code}, 404 if code == "job_not_found" else 422)


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


if __name__ == "__main__":
    import uvicorn

    settings = Settings()
    uvicorn.run(app, host=settings.app_host, port=settings.app_port)
