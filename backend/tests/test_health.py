"""Phase 0 backend smoke test verifying config and FastAPI health endpoint."""

from __future__ import annotations

from fastapi.testclient import TestClient

from backend.api.main import app


def test_health_endpoint() -> None:
    """Health endpoint returns HTTP 200 and 40x40 grid metadata."""
    client = TestClient(app)
    resp = client.get("/api/health")
    assert resp.status_code == 200
    payload = resp.json()
    assert payload["status"] == "ok"
    assert payload["grid"] == {"nx": 40, "ny": 40, "n_cells": 1600}
