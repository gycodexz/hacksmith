"""Provenance FastAPI application."""

from __future__ import annotations

import os

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .api.routes import router

APP_VERSION = "0.9.0"


def _cors_origins() -> list[str]:
    """Allowed browser origins: PROVENANCE_CORS_ORIGINS (comma-separated) or ``*``."""
    raw = os.environ.get("PROVENANCE_CORS_ORIGINS", "*")
    origins = [o.strip() for o in raw.split(",") if o.strip()]
    return origins or ["*"]


def create_app() -> FastAPI:
    app = FastAPI(
        title="Provenance",
        version=APP_VERSION,
        description="Software intelligence platform",
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=_cors_origins(),
        allow_credentials=False,  # no cookies/sessions are used; "*" + credentials is invalid
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(router, prefix="/api/v1")

    @app.get("/health", tags=["meta"])
    def health() -> dict:
        return {"status": "ok", "service": "provenance", "version": APP_VERSION}

    return app


app = create_app()
