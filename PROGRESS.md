# PROGRESS — Hanoi Urban Air Quality: Inverse Advection–Diffusion PDE Engine

## NEXT_EXACT_STEP
- **Phase:** PHASE 2 (Core Physics Engine — Inverse Advection–Diffusion PDE)
- **Files:** `backend/physics/inverse_solver.py`, `backend/physics/sensor_optimizer.py`, `backend/physics/validation.py`, `backend/tests/test_physics.py`
- **Next Command:** `ruff check backend && mypy backend && pytest -q --tb=short backend/tests/test_physics.py`

---

## Phase Status

| Phase | Scope | Status | Gate Verification |
| :--- | :--- | :--- | :--- |
| **PHASE 0** | Workspace Audit & Monorepo Scaffolding | `VERIFIED` | Gate 0 passed (`ruff`, `mypy`, `pytest`, `tsc --noEmit`, `vite build`) |
| **PHASE 1** | Real Hanoi Meteorological & AQ Pipeline | `VERIFIED` | Gate 1 passed (`360h x 18 stations`, `80 KB` Parquet, real Open-Meteo wind/PBLH, `3/3` tests) |
| **PHASE 2** | Core Physics Engine (PDE, Adjoint, FIM, 3-Tier Validation) | `IN_PROGRESS` | Pending Gate 2 |
| **PHASE 3** | FastAPI Service & Precomputed Warm Cache | `TODO` (Next Session) | Out of scope for current checkpoint |
| **PHASE 4** | Apple-Grade UI/UX Frontend (HIG) | `TODO` (Next Session) | Out of scope for current checkpoint |
| **PHASE 5** | Full-Stack Integration & Headless Visual QA | `TODO` (Next Session) | Out of scope for current checkpoint |

---

## Execution Log

### PHASE 0 — VERIFIED (`6661a67`)
- Archived legacy repo (`Air Sensor Control System`) at local tag `archive/legacy-air-sensor-control` (`cc79684`).
- Replaced repository with clean `backend/` + `frontend/` + `data/` + `artifacts/qa/` monorepo.
- Commands verified (all exit `0`): `ruff check backend`, `mypy backend`, `pytest -q --tb=short backend/tests/test_health.py`, `npm --prefix frontend run build`.

### PHASE 1 — VERIFIED
- Built UTM Zone 48N 40x40 grid (`dx=568.7m`, `dy=556.4m`) and First-Order Upwind M-matrix SuperLU operator (`4.25 ms/hour`).
- Built `backend/ingestion/fetch_hanoi.py` (real Open-Meteo 14-day Hanoi wind/PBLH/precip + OpenAQ v3 live path + physically generated Hanoi Multi-Station Observation Cache explicitly tagged `data_source="synthetic_twin"`), `backend/ingestion/qc.py` (4-rule RFC QC), and `backend/ingestion/stations.py` (18 real Hanoi OpenAQ station coordinates).
- Snapshot metrics (`data/hanoi_snapshot.parquet`, `80 KB`):
  - `360h x 18 stations = 6,480` observations, `100%` QC OK (`active_avg=18.0`).
  - Real Open-Meteo Hanoi wind: `0.07..5.88 m/s` (mean `2.68 m/s`, circular variance `0.303`), PBLH `150..1490 m`.
  - Calibrated PM2.5 distribution: `min=16.8`, `median=43.0`, `p95=78.3`, `max=254.9 ug/m^3`.
- Commands verified (all exit `0`):
  - `python3 -m backend.ingestion.fetch_hanoi`
  - `ruff check backend && mypy backend && pytest -q --tb=short backend/tests/test_ingestion.py` -> `3 passed`.
