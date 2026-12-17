"""Serve the index with uvicorn src.app:app --no-proxy-headers."""
import json
import logging
import os
import sys
import time
from datetime import UTC, datetime
from typing import Literal
from uuid import uuid4
from zipfile import BadZipFile

from fastapi import FastAPI, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field, StrictBool
from requests import RequestException

from src import feedback, media, whatsapp
from src.clean import clean
from src.embed import ROOT, BudgetExceeded
from src.index import Index
from src.match import match
from src.ops import ip_hash, retry_after

UNAVAILABLE = "Search is unavailable. Try a cached example or try again later."


def strip_request(event, hint):
    request = event.get("request") or {}
    for field in ("data", "body", "query_string"):
        request.pop(field, None)
    return event


if dsn := os.getenv("SENTRY_DSN"):
    import sentry_sdk

    sentry_sdk.init(
        dsn=dsn, send_default_pii=False, traces_sample_rate=0, before_send=strip_request,
        max_request_body_size="never", include_local_variables=False,
    )

logger = logging.getLogger("polyfact.requests")
logger.handlers = [logging.StreamHandler(sys.stdout)]
logger.setLevel(logging.INFO)
logger.propagate = False

app = FastAPI(title="PolyFact")
app.include_router(media.router)
app.include_router(whatsapp.router)
try:
    engine = Index()
except (OSError, ValueError, KeyError, EOFError, BadZipFile):
    logging.getLogger(__name__).error("Could not load the index. Check the corpus and rebuild the index.")
    engine = None
app.state.get_engine = lambda: engine


class Forward(BaseModel):
    query: str = Field(min_length=1, max_length=4000)


class Feedback(Forward):
    factcheck_id: str
    score: float = Field(ge=-1, le=1)
    band: Literal["Fact-check found", "Possibly related", "No fact-check found"]
    label: Literal["right", "wrong"]
    share: StrictBool = False


async def check_limit(ip):
    try:
        wait = await run_in_threadpool(retry_after, ip)
    except RuntimeError:
        return JSONResponse({"detail": UNAVAILABLE}, status_code=503)
    if wait:
        return JSONResponse({"detail": "Too many requests."}, status_code=429,
                            headers={"Retry-After": str(wait)})


@app.middleware("http")
async def log_request(request: Request, call_next):
    start = time.perf_counter()
    ip = request.client.host if request.client else ""
    if os.getenv("TRUST_PROXY") == "1":
        ip = request.headers.get("X-Forwarded-For", "").split(",", 1)[0].strip() or ip
    request_id = request.state.request_id = str(uuid4())
    path = request.url.path
    fields = request.state.fields = {}
    status = 500
    try:
        response = None
        if request.method == "POST" and path in ("/api/match", "/api/feedback"):
            if path == "/api/match":
                fields.update(top_score=None, band=None, lang=None)
            response = await check_limit(ip)
        if response is None:
            response = await call_next(request)
        status = response.status_code
        response.headers["X-Request-ID"] = request_id
        return response
    finally:
        logger.info(json.dumps(dict(
            ts=datetime.now(UTC).isoformat(), request_id=request_id, method=request.method, path=path,
            status=status, latency_ms=round((time.perf_counter() - start) * 1000, 2),
            ip_hash=ip_hash(ip), **fields,
        )))


@app.exception_handler(Exception)
async def server_error(request: Request, exc):
    return JSONResponse({"detail": "Internal server error"}, status_code=500,
                        headers={"X-Request-ID": request.state.request_id})


@app.get("/", include_in_schema=False)
def home():
    return FileResponse(ROOT / "src/static/index.html")


@app.get("/healthz")
def health():
    return {"status": "ok"}


@app.get("/readyz")
def ready():
    if engine is None or not engine.ready():
        raise HTTPException(503, "Index unavailable.")
    return {"status": "ok"}


@app.post("/api/feedback")
def give_feedback(message: Feedback):
    if engine is None:
        raise HTTPException(503, UNAVAILABLE)
    if not any(row["id"] == message.factcheck_id for row in engine.rows):
        raise HTTPException(422, "Unknown fact-check.")
    feedback.save(message)
    return {"status": "ok"}


@app.post("/api/match")
def search(message: Forward, request: Request):
    if not any(c.isalnum() for c in clean(message.query)):
        raise HTTPException(422, "Include a claim with words or numbers.")
    if engine is None:
        raise HTTPException(503, UNAVAILABLE)
    try:
        result = match(engine, message.query)
    except BudgetExceeded:
        raise HTTPException(503, "Daily search budget reached. Try again tomorrow.") from None
    except (RequestException, RuntimeError):
        raise HTTPException(503, UNAVAILABLE) from None
    top = result["results"][0] if result["results"] else {}
    request.state.fields.update(top_score=top.get("score"), band=result["band"], lang=top.get("lang"))
    return result
