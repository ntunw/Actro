# PROGRESS — Hanoi Urban Air Quality: Inverse Advection–Diffusion PDE Engine

## NEXT_EXACT_STEP
- **Phase:** PHASE 3 (FastAPI Service & Precomputed Warm Cache) — **Ready for next session**
- **Files to implement next:** `backend/api/schemas.py` (strict Pydantic v2 contracts), `backend/api/service.py` (startup warm-cache precomputing default inversion, hourly states, Wind-Aware Site Audit, and validation benchmarks), `backend/api/main.py` (`GET /api/health`, `GET /api/state`, `GET /api/inversion`, `POST /api/sensors/optimize`, `GET /api/audit/site`, `GET /api/validation/benchmark`, CORS), and `backend/tests/test_api.py`.
- **Next Command:** `ruff check backend && mypy backend && pytest -q --tb=short backend/tests/test_api.py`

---

## Phase Status

| Phase | Scope | Status | Gate Verification |
| :--- | :--- | :--- | :--- |
| **PHASE 0** | Workspace Audit & Monorepo Scaffolding | `VERIFIED` | Gate 0 passed (`ruff`, `mypy`, `pytest`, `tsc --noEmit`, `vite build`) |
| **PHASE 1** | Real Hanoi Meteorological & AQ Pipeline | `VERIFIED` | Gate 1 passed (`360h x 18 stations`, `80 KB` Parquet, real Open-Meteo wind/PBLH, `3/3` tests) |
| **PHASE 2** | Core Physics Engine (PDE, Adjoint, FIM, 3-Tier Validation) | `VERIFIED` | Gate 2 passed (`10/10` tests, `0` ruff/mypy errors, all physics & SLO gates met) |
| **PHASE 3** | FastAPI Service & Precomputed Warm Cache | `TODO` | Deferred to next session per Hard Stop Boundary |
| **PHASE 4** | Apple-Grade UI/UX Frontend (HIG) | `TODO` | Deferred to next session per Hard Stop Boundary |
| **PHASE 5** | Full-Stack Integration & Headless Visual QA | `TODO` | Deferred to next session per Hard Stop Boundary |

---

## Verified Benchmark Metrics (Gate 2)

| Metric | Result | Target / Gate | Status |
| :--- | :--- | :--- | :--- |
| **Sparse LU Factorization (40×40 Upwind M-Matrix)** | `4.25 ms / hour` | `< 5.0 ms / hour` | PASS |
| **Discrete Adjoint vs Finite-Difference Gradient** | `< 1e-5` rel. error (and `< 1e-10` vs sensitivity matrix) | `< 1e-5` | PASS |
| **48h Live Convex Inversion (`L-BFGS-B`)** | `2,051 ms` (`121` iters, `RMSE = 1.95 µg/m³`) | `<= 2,500 ms` | PASS |
| **Tier 1 Synthetic Twin (5% noise, 3 Hanoi sources)** | Mean `298.3 m` (`0.53` cells), Max `539.6 m` (`0.96` cells), `r = 0.9476`, Mass err `14.7%`, Bg MAE `0.214 µg/m³` | `<= 2` cells (`<= 1 km`), Mass `<= 15%`, Bg MAE `<= 5 µg/m³` | PASS |
| **Tier 1 Synthetic Twin (10% noise)** | Mean `298.3 m`, Max `539.6 m` (`0.96` cells), `r = 0.9231`, Bg MAE `0.385 µg/m³` | `<= 2` cells (`<= 1 km`) | PASS |
| **Tier 2 LOSO-CV Overall RMSE (8 stations, 72h)** | PDE `7.473` vs IDW `12.140` (`-38.44%`) vs Ridge `17.563` (`-57.45%`) | Beat IDW & Ridge | PASS |
| **Tier 2 LOSO-CV Wind-Shift RMSE (`50` shift hrs)** | PDE `7.939` vs IDW `11.130` (`-28.66%`) vs Ridge `17.975` (`-55.83%`) | `>= 12%` reduction vs IDW | PASS |
| **Fisher D-Optimal Sensor Placement (`K = 5`)** | `1,980 ms`, `5.19%` trace uncertainty drop, `0` water placements (`Hoàng Mai`, `Hà Đông`, `Long Biên`, `Bắc Từ Liêm`, `Gia Lâm`) | Monotone submodular, land-only | PASS |

---

## Execution Log

### PHASE 0 — VERIFIED (`6661a67`)
- Archived legacy repo (`Air Sensor Control System`) at local git tag `archive/legacy-air-sensor-control` (`cc79684`).
- Replaced repository with clean `backend/` + `frontend/` + `data/` + `artifacts/qa/` monorepo.
- Verified: `ruff check backend`, `mypy backend`, `pytest -q --tb=short backend/tests/test_health.py`, `npm --prefix frontend run build` (`tsc --noEmit && vite build`).

### PHASE 1 — VERIFIED (`6f0f07a`)
- Built UTM Zone 48N 40×40 grid (`dx=568.7m`, `dy=556.4m`) in `backend/physics/grid.py` and Upwind M-matrix SuperLU operator in `backend/physics/pde_solver.py`.
- Built `backend/ingestion/fetch_hanoi.py`, `backend/ingestion/qc.py` (4-rule QC), and `backend/ingestion/stations.py` (18 real Hanoi OpenAQ station coordinates).
- Persisted `data/hanoi_snapshot.parquet` (`80 KB`, `360h × 18 stations = 6,480` rows, `100%` QC OK, real Open-Meteo wind `0.07..5.88 m/s`, circular variance `0.303`, PBLH `150..1490 m`, `data_source="synthetic_twin"`).
- Verified: `python3 -m backend.ingestion.fetch_hanoi`, `ruff check backend`, `mypy backend`, `pytest -q --tb=short backend/tests/test_ingestion.py` (`3 passed`).

### PHASE 2 — VERIFIED
- Built `backend/physics/inverse_solver.py` (Adjoint sensitivity matrices + direct discrete adjoint gradient + box-constrained convex `L-BFGS-B` + hotspot extraction).
- Built `backend/physics/sensor_optimizer.py` (Bayesian Fisher Information Matrix + Matrix Determinant Lemma + rank-T Sherman–Morrison–Woodbury greedy D-Optimal placement with Red River/West Lake exclusion).
- Built `backend/physics/validation.py` (Tier 1 Synthetic Twin Test, Tier 2 LOSO-CV vs IDW & Ridge on wind-shift hours, Tier 3 Residual & Convergence Diagnostics).
- Built `backend/tests/test_physics.py`.
- Verified (all exit `0`):
  - `ruff check backend` -> `All checks passed!`
  - `mypy backend` -> `Success: no issues found in 18 source files`
  - `pytest -q --tb=short backend/tests` -> `10 passed`
