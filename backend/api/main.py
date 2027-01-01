"""Production FastAPI service for Hanoi Inverse Advection-Diffusion PDE Engine."""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from backend.api.schemas import (
    HealthResponse,
    HourlyStateResponse,
    InversionResponse,
    SensorOptimizeRequest,
    SensorOptimizeResponse,
    SiteAuditResponse,
    ValidationBenchmarkResponse,
)
from backend.api.service import engine_service
from backend.config import settings

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    """Warm up the Inverse PDE cache at startup so interactive endpoints respond in < 50ms."""
    if not engine_service.ready:
        engine_service.initialize()
    yield


app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    description="Hệ thống truy vết nguồn phát thải & tái tạo trường bụi mịn PM2.5 Hà Nội bằng Bài toán Ngược PDE.",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:4173",
        "http://127.0.0.1:4173",
        "http://localhost:3000",
        "http://127.0.0.1:3000",
    ],
    allow_credentials=True,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["*"],
)


@app.exception_handler(Exception)
async def global_exception_handler(_request: Request, exc: Exception) -> JSONResponse:
    """Prevent leaking raw Python tracebacks to API clients."""
    logger.exception("Unhandled API error: %s", exc)
    return JSONResponse(
        status_code=500,
        content={"detail": "Lỗi nội bộ hệ thống tính toán PDE. Vui lòng thử lại sau."},
    )


def _ensure_ready() -> None:
    if not engine_service.ready:
        engine_service.initialize()


@app.get("/api/health", response_model=HealthResponse)
def get_health() -> HealthResponse:
    """Return service status, grid metadata, data provenance flag, and cache readiness."""
    _ensure_ready()
    return engine_service.get_health()


@app.get("/api/state", response_model=HourlyStateResponse)
def get_hourly_state(
    hour_index: int = Query(default=0, ge=0, description="Chỉ số khung giờ trong cửa sổ 72 giờ"),
) -> HourlyStateResponse:
    """Return reconstructed 40x40 PM2.5 field, wind vectors, PBLH, and station readings for hour_index."""
    _ensure_ready()
    try:
        return engine_service.get_state(hour_index)
    except IndexError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.get("/api/inversion", response_model=InversionResponse)
def get_inversion() -> InversionResponse:
    """Return reconstructed hidden emission map S(x,y), hotspots, attribution split, and loss curve."""
    _ensure_ready()
    return engine_service.get_inversion()


@app.post("/api/sensors/optimize", response_model=SensorOptimizeResponse)
def post_optimize_sensors(payload: SensorOptimizeRequest) -> SensorOptimizeResponse:
    """Recommend top-K Fisher D-Optimal sensor coordinates in Hanoi."""
    _ensure_ready()
    return engine_service.optimize_sensors(k=payload.k, exclude_water=payload.exclude_water)


@app.get("/api/audit/site", response_model=SiteAuditResponse)
def get_site_audit(
    lat: float = Query(..., description="Vĩ độ WGS84 trong phạm vi Hà Nội (20.92–21.12)"),
    lon: float = Query(..., description="Kinh độ WGS84 trong phạm vi Hà Nội (105.72–105.94)"),
    hour_index: int = Query(default=0, ge=0, description="Khung giờ hiện tại đang xem"),
) -> SiteAuditResponse:
    """Wind-Aware Site Audit for any clicked location inside Hanoi."""
    _ensure_ready()
    try:
        return engine_service.audit_site(lat=lat, lon=lon, hour_index=hour_index)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.get("/api/validation/benchmark", response_model=ValidationBenchmarkResponse)
def get_validation_benchmark() -> ValidationBenchmarkResponse:
    """Return 3-tier scientific validation metrics (Synthetic Twin, LOSO-CV vs IDW/Ridge, Adjoint check)."""
    _ensure_ready()
    return engine_service.get_validation_benchmark()
