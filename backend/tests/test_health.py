"""Backend smoke test verifying config and FastAPI health endpoint."""

from __future__ import annotations

from fastapi.testclient import TestClient

from backend.api.main import app


def test_health_endpoint() -> None:
    """Health endpoint returns HTTP 200 and 40x40 grid metadata."""
    with TestClient(app) as client:
        resp = client.get("/api/health")
    assert resp.status_code == 200
    payload = resp.json()
    assert payload["status"] == "ok"
    assert payload["cache_ready"] is True
    assert payload["grid"]["nx"] == 40
    assert payload["grid"]["ny"] == 40
    assert payload["grid"]["n_cells"] == 1600
