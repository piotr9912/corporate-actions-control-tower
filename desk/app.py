import asyncio
import json
import os
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import Field, StrictBool

from . import store
from .flow import AS_OF, Notice, Strict, analyze

ROOT = Path(__file__).resolve().parents[1]


def sample(name):
    return json.loads((ROOT / "samples" / (name + ".json")).read_text(encoding="utf-8"))


def seed():
    store.init()
    if not store.latest():
        for row in asyncio.run(analyze([Notice(**n) for n in sample("notices")])):
            store.ingest(row)


@asynccontextmanager
async def startup(app):
    await asyncio.to_thread(seed)
    yield


app = FastAPI(
    title="Beacon | Corporate actions", lifespan=startup, docs_url=None, redoc_url=None
)
app.mount("/static", StaticFiles(directory=ROOT / "desk/static"), name="static")


@app.middleware("http")
async def local(request: Request, call_next):
    host = request.headers.get("host")
    if host not in ("127.0.0.1:8010", "localhost:8010") or request.headers.get(
        "origin"
    ) not in (None, "http://" + host):
        return JSONResponse({"detail": "Unsupported host or origin"}, 403)
    if request.method == "POST":
        size = request.headers.get("content-length", "")
        if not size.isdecimal() or len(size) > 5 or int(size) > 12000:
            return JSONResponse({"detail": "Invalid size"}, 413)
        if request.headers.get("content-type", "").split(";")[0] != "application/json":
            return JSONResponse({"detail": "JSON required"}, 415)
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-store"
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; frame-ancestors 'none'; object-src 'none'"
    )
    return response


@app.exception_handler(store.Conflict)
async def conflict(request, exc):
    return JSONResponse({"detail": str(exc)}, 409)


@app.get("/")
def home():
    return FileResponse(ROOT / "desk/static/index.html")


@app.get("/api/cases")
def cases():
    return dict(
        items=store.latest(),
        as_of=AS_OF,
        model=bool(os.getenv("BEACON_MODEL")),
        database="PostgreSQL" if os.getenv("BEACON_DATABASE_URL") else "SQLite",
    )


@app.get("/api/cases/{event}")
def audit(event: str):
    data = store.history(event)
    if not data:
        raise HTTPException(404, "Unknown event")
    return data


@app.get("/api/example/{name}")
def example(name: Literal["amendment", "corrected"]):
    return sample(name)


class Feed(Strict):
    notice: Notice
    use_model: StrictBool = False


@app.post("/api/notices")
def intake(body: Feed):
    return store.ingest(asyncio.run(analyze([body.notice], body.use_model))[0])


class Review(Strict):
    version: int = Field(strict=True, ge=1)
    state: Literal["Ready", "Escalated"]
    note: str = Field(min_length=5, max_length=400)


@app.post("/api/cases/{event}/review")
def review(event: str, body: Review):
    try:
        return store.decide(event, body.version, body.state, body.note)
    except KeyError:
        raise HTTPException(404, "Unknown event")
