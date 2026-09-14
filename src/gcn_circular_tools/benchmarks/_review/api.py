"""FastAPI transport for the local benchmark reviewer."""

from contextlib import asynccontextmanager
from html import escape
from pathlib import Path
import secrets
from typing import Literal

from fastapi import Depends
from fastapi import FastAPI
from fastapi import Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse
from fastapi.responses import HTMLResponse
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from pydantic import ConfigDict
from pydantic import Field
from pydantic import StrictStr

from .inspection import SCHEMA
from .inspection import to_payload
from .store import InvalidDraft
from .store import MissingRecord
from .store import ReviewError
from .store import ReviewStore
from .store import RevisionConflict

ASSETS = Path(__file__).with_name("static")


class DraftRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    draft: StrictStr
    revision: StrictStr


class ComparisonRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    label_text: StrictStr
    prediction_index: int = Field(ge=0, strict=True)
    view: Literal["raw", "normalized"]
    revision: StrictStr


def create_app(store: ReviewStore, origin: str, on_start=None) -> FastAPI:
    """Create an application with independent reads and serialized saves."""
    token = secrets.token_urlsafe(32)

    @asynccontextmanager
    async def lifespan(app):
        if on_start is not None:
            on_start()
        yield

    app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)

    @app.middleware("http")
    async def local_session(request: Request, call_next):
        if request.headers.get("host") != origin.split("://", 1)[1]:
            return JSONResponse({"error": "Unexpected local host."}, status_code=403)
        if request.headers.get("origin") not in (None, origin):
            return JSONResponse({"error": "Unexpected request origin."}, status_code=403)
        if request.method == "POST":
            if request.headers.get("x-review-token") != token:
                return JSONResponse({"error": "Invalid review session token."}, status_code=403)
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Content-Security-Policy"] = "default-src 'self'; frame-ancestors 'none'"
        return response

    @app.exception_handler(ReviewError)
    async def review_error(request, error):
        status = (
            409
            if isinstance(error, RevisionConflict)
            else 404 if isinstance(error, MissingRecord) else (422 if isinstance(error, InvalidDraft) else 400)
        )
        details = to_payload(error.result) if isinstance(error, InvalidDraft) else None
        return JSONResponse({"error": str(error), "details": details}, status_code=status)

    @app.exception_handler(RequestValidationError)
    async def request_error(request, error):
        details = [
            {"path": ".".join(map(str, item["loc"])), "message": item["msg"], "level": "error"}
            for item in error.errors()
        ]
        return JSONResponse({"error": "Invalid request.", "details": {"diagnostics": details}}, status_code=422)

    @app.exception_handler(OSError)
    async def file_error(request, error):
        return JSONResponse({"error": f"File operation failed: {error}"}, status_code=500)

    def snapshot():
        return store.load_snapshot()

    def response(value):
        return JSONResponse(to_payload(value))

    @app.get("/api/circulars")
    def circulars(current=Depends(snapshot)):
        return response(store.summaries(current))

    @app.get("/api/circulars/{identifier}")
    def circular(identifier: int, current=Depends(snapshot)):
        return response(store.record(current, identifier))

    @app.get("/api/schema")
    def schema():
        return SCHEMA

    @app.post("/api/circulars/{identifier}/validate")
    def validate(identifier: int, body: DraftRequest, current=Depends(snapshot)):
        result, _ = store.validate(current, identifier, body.draft, body.revision)
        return response(result)

    @app.post("/api/circulars/{identifier}/save")
    def save(identifier: int, body: DraftRequest):
        return response(store.save(identifier, body.draft, body.revision))

    @app.post("/api/circulars/{identifier}/compare")
    def compare(identifier: int, body: ComparisonRequest, current=Depends(snapshot)):
        return response(
            store.selected_comparison(
                current,
                identifier,
                body.label_text,
                body.prediction_index,
                body.view,
                body.revision,
            )
        )

    @app.get("/")
    def index():
        files = "".join(
            f'<div><dt>{label}</dt><dd title="{escape(str(path))}">{escape(path.name)}</dd></div>'
            for label, path in (
                ("Manifest", store.manifest_path),
                ("Labels", store.labels_path),
                ("Predictions", store.predictions_path),
            )
        )
        html = (ASSETS / "index.html").read_text().replace("REVIEW_SESSION_TOKEN", token)
        return HTMLResponse(html.replace("REVIEW_INPUT_FILES", files))

    @app.get("/app.js")
    def javascript():
        return FileResponse(ASSETS / "app.js", media_type="text/javascript")

    @app.get("/style.css")
    def css():
        return FileResponse(ASSETS / "style.css", media_type="text/css")

    return app
