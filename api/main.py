"""Private single-host replay. No request bodies, credentials or customer paths in logs."""

import logging
import os
import secrets
from collections import Counter, deque
from math import ceil
from pathlib import Path as LocalPath
from time import monotonic
from typing import Literal

from fastapi import APIRouter, Depends, FastAPI, HTTPException, Path, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, ConfigDict, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware

from next_basket.evaluation import metrics
from next_basket.inference import describe, load_bundle, recommend
from next_basket.release import approved
from next_basket.release import observed as outcomes

app = FastAPI(
    title="Next Basket",
    version="1.1",
    docs_url=None,
    redoc_url=None,
    description="Private October 2011 replay with independent outcome lookup.",
)
log = logging.getLogger("uvicorn.error")
bearer = HTTPBearer(auto_error=False)
started = monotonic()
counts = Counter()
durations = deque(maxlen=512)


def require_key():
    try:
        file = os.environ.get("BASKET_TOKEN_FILE")
        key = (
            LocalPath(file).read_text(encoding="utf8").strip()
            if file
            else os.getenv("BASKET_TOKEN", "")
        )
    except (OSError, ValueError):
        key = ""
    if (
        not 32 <= len(key) <= 256
        or not key.isascii()
        or not key.isprintable()
        or any(c.isspace() for c in key)
    ):
        raise HTTPException(503, "Private service is not configured")
    return key


def authorize(credentials: HTTPAuthorizationCredentials | None = Depends(bearer)):
    expected = require_key()
    if not credentials or not secrets.compare_digest(
        credentials.credentials.encode(), expected.encode()
    ):
        raise HTTPException(
            401, "Valid session key required", headers={"WWW-Authenticate": "Bearer"}
        )


private = APIRouter(dependencies=[Depends(authorize)])


@app.exception_handler(RequestValidationError)
async def invalid_input(request: Request, exc: RequestValidationError):
    return JSONResponse(
        {"detail": "Invalid input. Check the customer ID and policy."}, status_code=422
    )


@app.middleware("http")
async def instrument(request: Request, call_next):
    start = monotonic()
    request_id = secrets.token_hex(8)
    try:
        response = await call_next(request)
    except Exception as exc:
        log.error("request_failure id=%s error_type=%s", request_id, type(exc).__name__)
        response = JSONResponse({"detail": "Service error"}, status_code=500)
    elapsed = round((monotonic() - start) * 1000, 2)
    status = response.status_code
    # Fixed status bins. Never record raw URLs, IDs, payloads or headers.
    counts[f"{status // 100}xx"] += 1
    if status == 401:
        counts["unauthorized"] += 1
    if (
        request.scope.get("route")
        and request.scope["route"].path == "/recommendations"
        and status == 200
    ):
        durations.append(elapsed)
        counts["predictions"] += 1
    if status >= 500:
        log.warning("request_failed id=%s status=%s elapsed_ms=%s", request_id, status, elapsed)
    response.headers.update(
        {
            "X-Request-ID": request_id,
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
            "Referrer-Policy": "no-referrer",
            "Content-Security-Policy": "default-src 'none'; frame-ancestors 'none'",
        }
    )
    return response


app.add_middleware(
    TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "api", "testserver"]
)


@app.get("/livez")
def live():
    return {"status": "alive"}


@app.get("/docs", response_class=HTMLResponse, include_in_schema=False)
def docs():
    return """<!doctype html><html lang="en"><title>Basket Lab API</title>
    <main><h1>Basket Lab · private API</h1>
    <p>GET /livez checks the process. GET /health verifies prediction readiness.</p>
    <p>Protected requests require the session key as an Authorization bearer token.
    Keep it out of URLs. See docs/api.md for usage.</p>
    <ul><li>GET /customers</li><li>GET /customers/{customer_id}/history</li>
    <li>POST /recommendations</li><li>GET /evaluation/{customer_id}</li>
    <li>GET /models/metrics</li><li>GET /monitor</li></ul>
    <a href="/openapi.json">OpenAPI schema</a></main></html>"""


@private.get("/monitor")
async def monitor():
    ordered = sorted(durations)
    return {
        "uptime_seconds": int(monotonic() - started),
        "requests": dict(counts),
        "window_size": len(ordered),
        "capacity": durations.maxlen,
        "prediction_p95_ms": ordered[ceil(len(ordered) * 0.95) - 1] if ordered else None,
    }


class Prediction(BaseModel):
    model_config = ConfigDict(extra="forbid")
    customer_id: int = Field(gt=0, strict=True)
    policy: Literal["selected", "learned", "baseline"] = "selected"


def get_bundle():
    try:
        return load_bundle()
    except (OSError, RuntimeError, ValueError, KeyError, TypeError, ImportError, EOFError) as err:
        raise HTTPException(503, "Verified model unavailable. Check the local release.") from err


@app.get("/health")
def health():
    require_key()
    bundle = get_bundle()
    return {
        "status": "ready",
        "cutoff": str(bundle["snapshot"].cutoff.date()),
        "model": bundle["spec"]["selected"],
        "version": bundle["manifest"][:12],
    }


@private.get("/customers")
def customers(include_fallback: bool = Query(False)):
    snap = get_bundle()["snapshot"]
    return {"customers": sorted(snap.histories) if include_fallback else snap.customers}


@private.get("/customers/{customer_id}/history")
def history(customer_id: int = Path(gt=0)):
    snap = get_bundle()["snapshot"]
    if customer_id not in snap.histories:
        raise HTTPException(404, "Unknown customer at this cutoff")
    return [
        {"time": str(d), "items": [describe(snap, s) for s in basket]}
        for d, basket in reversed(snap.histories[customer_id])
    ]


@private.post("/recommendations")
def recommendations(request: Prediction):
    try:
        return recommend(get_bundle(), request.customer_id, request.policy)
    except KeyError as err:
        raise HTTPException(404, "Unknown customer at this cutoff") from err


@private.get("/models/metrics")
def model_metrics():
    get_bundle()
    return approved()["metrics"]


@private.get("/evaluation/{customer_id}")
def evaluation(
    customer_id: int = Path(gt=0), policy: Literal["selected", "learned", "baseline"] = "selected"
):
    bundle = get_bundle()
    if customer_id not in bundle["snapshot"].customers:
        raise HTTPException(404, "Outside the evaluated cohort")
    try:
        target = outcomes().get(customer_id)
    except (OSError, RuntimeError, ValueError, KeyError, TypeError, EOFError) as exc:
        raise HTTPException(503, "Verified outcomes unavailable") from exc
    if target is None:
        return {"returned": False, "items": [], "metrics": None}
    when, actual = target
    recs = recommend(bundle, customer_id, policy)
    picks = [p["code"] for p in recs["items"]]
    return {
        "returned": True,
        "time": str(when),
        "items": list(actual),
        "metrics": metrics(picks, actual),
    }


app.include_router(private)
