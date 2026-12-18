import os
import secrets
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from .catalog import Call, catalog
from .data import ROOT
from .policy import Refusal
from .service import Service


def failure(code, message, status=200):
    return JSONResponse(
        {"ok": False, "error": {"code": code, "message": message}}, status_code=status
    )


def create_app(directory, token=""):
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    service = Service(directory)

    @app.middleware("http")
    async def guard(request: Request, call_next):
        if token and request.url.path != "/health":
            auth = request.headers.get("authorization", "").encode()
            if not secrets.compare_digest(auth, ("Bearer " + token).encode()):
                return failure("forbidden", "Service credential required.", 403)
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        return response

    @app.exception_handler(RequestValidationError)
    async def malformed(request, exc):
        return failure(
            "invalid_request", "Supply JSON with caller_id, role and an args object."
        )

    @app.exception_handler(Refusal)
    async def refused(request, exc):
        return failure(exc.code, str(exc))

    @app.exception_handler(OSError)
    async def unavailable(request, exc):
        return failure(
            "invalid_request", "Unable to persist changes. Contact the operator.", 503
        )

    @app.get("/health")
    def health():
        return {"ok": True}

    @app.get("/tools")
    def tools():
        return list(catalog())

    @app.post("/tools/{name}")
    def run(name: str, call: Call):
        return {"ok": True, "data": service.call(name, call)}

    @app.post("/reset")
    def reset():
        service.reset()
        return {"ok": True, "data": {}}

    return app


app = create_app(
    Path(os.getenv("STATE_DIR", str(ROOT))), os.getenv("SERVICE_TOKEN", "")
)
