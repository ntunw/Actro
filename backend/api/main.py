"""FastAPI application entry point (Phase 0 health scaffold; full routes in Phase 3)."""

from __future__ import annotations

from fastapi import FastAPI
from pydantic import BaseModel

from backend.config import settings

app = FastAPI(title=settings.app_name, version=settings.app_version)


class HealthResponse(BaseModel):
    status: str
    service: str
    version: str
    grid: dict[str, int]


@app.get("/api/health", response_model=HealthResponse)
def health() -> HealthResponse:
    """Return service liveness and spatial grid configuration."""
    return HealthResponse(
        status="ok",
        service=settings.app_name,
        version=settings.app_version,
        grid={"nx": settings.nx, "ny": settings.ny, "n_cells": settings.nx * settings.ny},
    )
