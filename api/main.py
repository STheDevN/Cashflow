"""CashFlow IQ FastAPI application entry point."""

from __future__ import annotations

import os

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import ValidationError

from api.routers import (
    ai,
    auth,
    cashflow,
    dashboard,
    documents,
    invoices,
    parties,
    payables,
    reports,
    settings as settings_router,
)
from src.config.settings import get_settings
from src.database.connection import init_db
from src.utils.observability import capture_exception, configure_logging, init_sentry

_settings = get_settings()
configure_logging(_settings.log_level, json_format=_settings.is_production)
init_sentry(_settings.sentry_dsn, environment=_settings.app_env)

app = FastAPI(
    title="CashFlow IQ API",
    version="2.0.0",
    docs_url=None if _settings.is_production else "/api/docs",
    redoc_url=None,
)

# Configure CORS origins (supports Vercel production URL, previews & localhost dev)
_raw_origins = os.getenv(
    "CORS_ORIGINS",
    "http://localhost:3000,http://127.0.0.1:3000",
)
_origins = [o.strip().rstrip("/") for o in _raw_origins.split(",") if o.strip()]

app.add_middleware(
    CORSMiddleware,
    allow_origins=_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["*"],
)


@app.middleware("http")
async def security_headers_middleware(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    return response


@app.on_event("startup")
def _on_startup() -> None:
    init_db()


@app.exception_handler(ValueError)
async def _value_error_handler(request: Request, exc: ValueError):
    return JSONResponse(status_code=400, content={"detail": str(exc)})


@app.exception_handler(PermissionError)
async def _permission_error_handler(request: Request, exc: PermissionError):
    return JSONResponse(status_code=403, content={"detail": str(exc)})


@app.exception_handler(FileNotFoundError)
async def _not_found_handler(request: Request, exc: FileNotFoundError):
    return JSONResponse(status_code=404, content={"detail": str(exc)})


@app.exception_handler(ValidationError)
async def _validation_error_handler(request: Request, exc: ValidationError):
    msgs = [e.get("msg", "Invalid input") for e in exc.errors()]
    return JSONResponse(status_code=422, content={"detail": "; ".join(msgs)})


@app.exception_handler(Exception)
async def _generic_error_handler(request: Request, exc: Exception):
    capture_exception(exc, path=str(request.url.path), method=request.method)
    return JSONResponse(status_code=500, content={"detail": "Internal server error."})


@app.get("/api/health")
def health_check():
    return {
        "status": "ok",
        "version": "2.0.0",
        "env": _settings.app_env,
        "db_backend": "sqlite" if _settings.is_sqlite else "postgres",
        "storage_backend": _settings.effective_storage_backend,
        "ai_provider": _settings.active_ai_provider or "local_grounded",
    }


app.include_router(auth.router, prefix="/api/auth", tags=["auth"])
app.include_router(dashboard.router, prefix="/api/dashboard", tags=["dashboard"])
app.include_router(parties.router, prefix="/api/parties", tags=["parties"])
app.include_router(invoices.router, prefix="/api/invoices", tags=["invoices"])
app.include_router(payables.router, prefix="/api/payables", tags=["payables"])
app.include_router(cashflow.router, prefix="/api/cashflow", tags=["cashflow"])
app.include_router(documents.router, prefix="/api/documents", tags=["documents"])
app.include_router(reports.router, prefix="/api/reports", tags=["reports"])
app.include_router(ai.router, prefix="/api/ai", tags=["ai"])
app.include_router(settings_router.router, prefix="/api/settings", tags=["settings"])
