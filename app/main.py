from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.settings import Settings, load_candidate


@asynccontextmanager
async def lifespan(app: FastAPI):
    load_candidate(Settings())
    yield


app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


if __name__ == "__main__":
    import uvicorn

    settings = Settings()
    uvicorn.run(app, host=settings.app_host, port=settings.app_port)
