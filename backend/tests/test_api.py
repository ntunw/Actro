"""Gate 3 API test suite: contracts, edge cases (HTTP 422), finite JSON, and <150ms latency."""

from __future__ import annotations

import json
import math
import time
from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient

from backend.api.main import app


@pytest.fixture(scope="module")
def client() -> Iterator[TestClient]:
    with TestClient(app) as tc:
        yield tc


def _assert_all_finite(obj: Any) -> None:
    if isinstance(obj, float):
        assert math.isfinite(obj), f"Non-finite float in API response: {obj}"
    elif isinstance(obj, list):
        for item in obj:
            _assert_all_finite(item)
    elif isinstance(obj, dict):
        for val in obj.values():
            _assert_all_finite(val)


def test_health_endpoint_full_metadata(client: TestClient) -> None:
    t0 = time.perf_counter()
    resp = client.get("/api/health")
    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    assert resp.status_code == 200
    assert elapsed_ms < 150.0
    data = resp.json()
    _assert_all_finite(data)
    assert data["status"] == "ok"
    assert data["cache_ready"] is True
    assert data["data_source"] in {"real", "cached_real", "synthetic_twin"}
    assert data["n_hours"] == 72
    assert data["n_stations"] >= 8
    assert data["grid"]["nx"] == 40
    assert data["grid"]["ny"] == 40
    assert data["grid"]["n_cells"] == 1600


def test_state_endpoint_valid_and_out_of_range(client: TestClient) -> None:
    t0 = time.perf_counter()
    resp = client.get("/api/state?hour_index=12")
    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    assert resp.status_code == 200
    assert elapsed_ms < 150.0
    data = resp.json()
    _assert_all_finite(data)
    assert data["hour_index"] == 12
    assert len(data["pm25_grid"]) == 1600
    assert min(data["pm25_grid"]) >= 0.0
    assert len(data["wind_vectors"]) > 0
    assert len(data["stations"]) >= 8
    assert 150.0 <= data["pblh_m"] <= 2500.0

    # Out-of-range hour_index -> clean HTTP 422
    bad_hi = client.get("/api/state?hour_index=999")
    assert bad_hi.status_code == 422
    bad_neg = client.get("/api/state?hour_index=-1")
    assert bad_neg.status_code == 422


def test_inversion_endpoint_schema_and_latency(client: TestClient) -> None:
    t0 = time.perf_counter()
    resp = client.get("/api/inversion")
    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    assert resp.status_code == 200
    assert elapsed_ms < 150.0
    data = resp.json()
    _assert_all_finite(data)
    assert data["status"] == "converged"
    assert len(data["emission_grid"]) == 1600
    assert len(data["uncertainty_grid"]) == 1600
    assert len(data["cell_polygons"]) == 1600
    assert len(data["cell_centers"]) == 1600
    assert min(data["emission_grid"]) >= 0.0
    assert len(data["hotspots"]) >= 3
    assert math.isclose(data["local_share_pct"] + data["background_share_pct"], 100.0, abs_tol=0.15)
    assert len(data["loss_history"]) >= 5


def test_sensors_optimize_endpoint_and_bounds(client: TestClient) -> None:
    t0 = time.perf_counter()
    resp = client.post("/api/sensors/optimize", json={"k": 5, "exclude_water": True})
    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    assert resp.status_code == 200
    assert elapsed_ms < 150.0
    data = resp.json()
    _assert_all_finite(data)
    assert data["budget_k"] == 5
    assert len(data["recommendations"]) == 5
    assert len(data["fisher_gain_curve"]) == 6
    assert len(data["posterior_uncertainty_grid"]) == 1600
    assert data["total_uncertainty_reduction_pct"] > 0.0

    # Invalid k values -> HTTP 422
    assert client.post("/api/sensors/optimize", json={"k": 0}).status_code == 422
    assert client.post("/api/sensors/optimize", json={"k": 16}).status_code == 422


def test_site_audit_valid_and_out_of_bounds_vietnamese_422(client: TestClient) -> None:
    t0 = time.perf_counter()
    resp = client.get("/api/audit/site?lat=21.0285&lon=105.8542&hour_index=5")
    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    assert resp.status_code == 200
    assert elapsed_ms < 150.0
    data = resp.json()
    _assert_all_finite(data)
    assert data["district"] == "Hoàn Kiếm"
    assert 0.0 <= data["exposure_percentile"] <= 100.0
    assert data["modeled_pm25_mean_ugm3"] > 0.0
    assert data["uncertainty_radius_ugm3"] > 0.0
    assert math.isclose(
        data["attribution_breakdown"]["local_upwind_pct"]
        + data["attribution_breakdown"]["regional_background_pct"],
        100.0,
        abs_tol=0.15,
    )
    assert len(data["mitigation_recommendations"]) >= 3
    assert len(data["hourly_profile"]) >= 12

    # Out-of-bounds (Ho Chi Minh City) -> HTTP 422 with clear Vietnamese error message
    bad = client.get("/api/audit/site?lat=10.7769&lon=106.7009")
    assert bad.status_code == 422
    detail = bad.json()["detail"]
    assert "ngoài vùng tính toán Hà Nội" in detail


def test_validation_benchmark_endpoint(client: TestClient) -> None:
    t0 = time.perf_counter()
    resp = client.get("/api/validation/benchmark")
    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    assert resp.status_code == 200
    assert elapsed_ms < 150.0
    # Strict JSON (no NaN/Infinity tokens)
    parsed = json.loads(resp.text, parse_constant=lambda c: (_ for _ in ()).throw(ValueError(c)))
    _assert_all_finite(parsed)
    assert parsed["adjoint_gradient_max_rel_error"] < 1e-5
    assert parsed["twin_test"]["passed_slo"] is True
    assert parsed["twin_test"]["max_localization_error_cells"] <= 2.0
    assert parsed["loso_benchmark"]["pde_rmse"] < parsed["loso_benchmark"]["idw_rmse"]
    assert parsed["loso_benchmark"]["wind_shift_improvement_vs_idw_pct"] >= 12.0
    assert len(parsed["residual_diagnostics"]["loss_history"]) >= 5
