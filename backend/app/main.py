import shutil
import time
from collections.abc import AsyncIterator, Awaitable, Callable, Iterator
from contextlib import asynccontextmanager, contextmanager

from fastapi import FastAPI, HTTPException, Request, Response
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from sqlalchemy import text

from app import models  # noqa: F401  (registers tables)
from app.api import router
from app.config import get_settings
from app.db import Base, SessionLocal, engine
from app.observability import (
    HTTP_LATENCY,
    HTTP_REQUESTS,
    correlation_id,
    new_correlation_id,
    setup_logging,
    setup_tracing,
)
from app.seed import seed

STARTUP_LOCK_ID = 727274  # arbitrary application-wide key for the PostgreSQL advisory lock


@contextmanager
def startup_lock() -> Iterator[None]:
    """With several Uvicorn workers, schema creation and seeding must run one worker at a time
    (concurrent CREATE TABLE crashes with a unique violation). SQLite is single-process, so no lock."""
    if engine.dialect.name != "postgresql":
        yield
        return
    with engine.connect() as conn:
        conn.execute(text("SELECT pg_advisory_lock(:k)"), {"k": STARTUP_LOCK_ID})
        try:
            yield
        finally:
            conn.execute(text("SELECT pg_advisory_unlock(:k)"), {"k": STARTUP_LOCK_ID})


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    setup_logging()
    with startup_lock():
        Base.metadata.create_all(engine)
        if get_settings().seed_demo_data:
            with SessionLocal() as db:
                seed(db)
    yield


app = FastAPI(title="CloudPilot AI", version="0.1.0", lifespan=lifespan,
              description="Intent-driven infrastructure platform. Demo identities only; nothing is provisioned.")
app.include_router(router)
setup_tracing(app)


@app.middleware("http")
async def observe(request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
    cid = request.headers.get("x-correlation-id") or new_correlation_id()
    token = correlation_id.set(cid)
    start = time.monotonic()
    status = 500
    try:
        response = await call_next(request)
        status = response.status_code
        response.headers["x-correlation-id"] = cid
        return response
    finally:
        route = getattr(request.scope.get("route"), "path", "unmatched")
        HTTP_REQUESTS.labels(request.method, route, str(status)).inc()
        HTTP_LATENCY.labels(route).observe(time.monotonic() - start)
        correlation_id.reset(token)


@app.get("/healthz")
def healthz() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/readyz")
def readyz() -> dict[str, str]:
    try:
        with SessionLocal() as db:
            db.execute(text("SELECT 1"))
    except Exception as e:  # noqa: BLE001
        raise HTTPException(503, "database unavailable") from e
    if shutil.which(get_settings().opa_bin) is None:
        raise HTTPException(503, "policy engine (opa) not found")
    return {"status": "ready"}


@app.get("/metrics", include_in_schema=False)
def metrics() -> Response:
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)
