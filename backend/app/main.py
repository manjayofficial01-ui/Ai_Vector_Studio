"""Ai_Vector_Studio FastAPI application."""

from __future__ import annotations

from contextlib import asynccontextmanager
import logging
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from app import __version__
from app.api.v1 import router
from app.config import is_hosted, settings
from app.core.errors import AppError, app_error_handler
from app.core.security import SecurityMiddleware
from app.core.secrets import migrate_plaintext_keys
from app.db.database import init_db
from app.engines.providers.bootstrap import bootstrap_builtin_providers, bootstrap_xkiro_providers


@asynccontextmanager
async def lifespan(_: FastAPI):
    await init_db()
    await migrate_plaintext_keys()
    try:
        await bootstrap_builtin_providers()
    except Exception as exc:
        logging.getLogger(__name__).warning("Built-in provider bootstrap failed: %s", exc)
    try:
        await bootstrap_xkiro_providers()
    except Exception as exc:
        logging.getLogger(__name__).warning("Provider bootstrap failed: %s", exc)
    yield


app = FastAPI(
    title="Ai_Vector_Studio API",
    version=__version__,
    description="Model-agnostic AI image-to-vector reconstruction API",
    lifespan=lifespan,
)

# CORS is registered last so it remains the outermost middleware and can add
# headers to early 401/403/413 responses produced by the security layer.
app.add_middleware(SecurityMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins,
    allow_credentials=False,
    allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "Last-Event-ID", "Authorization"],
)
app.add_exception_handler(AppError, app_error_handler)
app.include_router(router)


@app.get("/health")
async def health() -> JSONResponse:
    return JSONResponse({"status": "ok", "service": "ai-vector-studio", "version": __version__})


@app.get("/api/v1/config/public")
async def public_config() -> dict[str, object]:
    """Only non-secret runtime settings are exposed to the browser."""
    return {
        "maxUploadBytes": settings.max_upload_bytes,
        "maxPixels": settings.max_pixels,
        "previewIntervalMs": settings.preview_interval_ms,
        "maxTakes": settings.max_generation_takes,
        "providerTypes": ["local-tracer", "mock", "openai-compatible", "native-svg", "custom-rest"],
    }


# The Electron shell passes an absolute path to the packaged frontend assets.
# Web deployments can omit the variable and use the adjacent frontend/dist.
import os

# On Vercel the Vite service serves the UI. Mounting a local dist here would
# shadow API routes inside the backend service.
if not is_hosted():
    _static_override = os.getenv("VECTOR_STUDIO_STATIC_DIR")
    _dist = (
        Path(_static_override)
        if _static_override
        else Path(__file__).resolve().parents[2] / "frontend" / "dist"
    )
    if _dist.is_dir():
        app.mount("/", StaticFiles(directory=str(_dist), html=True), name="spa")
