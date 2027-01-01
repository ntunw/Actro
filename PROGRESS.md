# PROGRESS — Hanoi Urban Air Quality: Inverse Advection–Diffusion PDE Engine

## NEXT_EXACT_STEP
- **Phase:** PHASE 4 (Apple-Grade UI/UX Frontend — HIG Craft)
- **Files to implement:** `frontend/package.json` (Tailwind CSS v4, MapLibre GL, Deck.gl 2D layers, Recharts, Lucide, Framer Motion), `frontend/src/types/api.ts`, `frontend/src/lib/api.ts`, `frontend/src/lib/colors.ts`, `frontend/src/components/HanoiMap.tsx`, `frontend/src/components/TopBar.tsx`, `frontend/src/components/InspectorSheet.tsx`, `frontend/src/components/TimelinePill.tsx`, `frontend/src/components/ValidationModal.tsx`, `frontend/src/App.tsx`.
- **Next Command:** `cd frontend && npx tsc --noEmit && npm run build`

---

## Phase Status

| Phase | Scope | Status | Gate Verification |
| :--- | :--- | :--- | :--- |
| **PHASE 0** | Workspace Audit & Monorepo Scaffolding | `VERIFIED` | Gate 0 passed (`ruff`, `mypy`, `pytest`, `tsc --noEmit`, `vite build`) |
| **PHASE 1** | Real Hanoi Meteorological & AQ Pipeline | `VERIFIED` | Gate 1 passed (`360h x 18 stations`, `80 KB` Parquet, real Open-Meteo wind/PBLH, `3/3` tests) |
| **PHASE 2** | Core Physics Engine (PDE, Adjoint, FIM, 3-Tier Validation) | `VERIFIED` | Gate 2 passed (`10/10` tests, `0` ruff/mypy errors, all physics & SLO gates met) |
| **PHASE 3** | FastAPI Service & Precomputed Warm Cache | `VERIFIED` | Gate 3 passed (`16/16` tests, all endpoints `< 10ms`, warm start `335ms`, strict finite JSON & HTTP 422) |
| **PHASE 4** | Apple-Grade UI/UX Frontend (HIG) | `IN_PROGRESS` | Pending Gate 4 |
| **PHASE 5** | Full-Stack Integration & Headless Visual QA | `TODO` | Pending Gate 5 |
| **PHASE 6** | Ruthless 20-Year Judge Audit & Remediation | `TODO` | Pending Audit |

---

## Verified Benchmark Metrics (Gate 2 & Gate 3)

| Metric | Result | Target / Gate | Status |
| :--- | :--- | :--- | :--- |
| **Sparse LU Factorization (40×40 Upwind M-Matrix)** | `4.25 ms / hour` | `< 5.0 ms / hour` | PASS |
| **Discrete Adjoint vs Finite-Difference Gradient** | `< 1e-5` rel. error (`< 1e-10` vs sensitivity matrix) | `< 1e-5` | PASS |
| **48h Live Convex Inversion (`L-BFGS-B`)** | `2,051 ms` (`121` iters, `RMSE = 1.95 µg/m³`) | `<= 2,500 ms` | PASS |
| **Tier 1 Synthetic Twin (5% noise, 3 Hanoi sources)** | Mean `298.3 m` (`0.53` cells), Max `539.6 m` (`0.96` cells), `r = 0.9476`, Mass err `14.7%`, Bg MAE `0.214 µg/m³` | `<= 2` cells (`<= 1 km`), Mass `<= 15%`, Bg MAE `<= 5 µg/m³` | PASS |
| **Tier 1 Synthetic Twin (10% noise)** | Mean `298.3 m`, Max `539.6 m` (`0.96` cells), `r = 0.9231`, Bg MAE `0.385 µg/m³` | `<= 2` cells (`<= 1 km`) | PASS |
| **Tier 2 LOSO-CV Overall RMSE (8 stations, 72h)** | PDE `7.473` vs IDW `12.140` (`-38.44%`) vs Ridge `17.563` (`-57.45%`) | Beat IDW & Ridge | PASS |
| **Tier 2 LOSO-CV Wind-Shift RMSE (`50` shift hrs)** | PDE `7.939` vs IDW `11.130` (`-28.66%`) vs Ridge `17.975` (`-55.83%`) | `>= 12%` reduction vs IDW | PASS |
| **Fisher D-Optimal Sensor Placement (`K = 5`)** | `1,980 ms` cold / `4.8 ms` warm, `5.19%` trace drop, `0` water cells (`Hoàng Mai`, `Hà Đông`, `Long Biên`, `Bắc Từ Liêm`, `Gia Lâm`) | Monotone submodular, land-only | PASS |
| **FastAPI Warm Startup & Endpoint Latency** | Startup `335 ms`; `/health` `7.3ms`, `/state` `4.0ms`, `/inversion` `5.0ms`, `/sensors/optimize` `4.8ms`, `/audit/site` `9.8ms`, `/validation/benchmark` `4.6ms` | `< 150 ms` | PASS |

---

## Execution Log

### PHASE 0 — VERIFIED (`6661a67`)
- Archived legacy repo (`Air Sensor Control System`) at local git tag `archive/legacy-air-sensor-control` (`cc79684`).
- Replaced repository with clean `backend/` + `frontend/` + `data/` + `artifacts/qa/` monorepo.

### PHASE 1 — VERIFIED (`6f0f07a`)
- Built UTM 48N 40×40 grid, Upwind M-matrix SuperLU operator, 4-rule QC, Open-Meteo real meteorology ingestion, and `data/hanoi_snapshot.parquet` (`80 KB`).

### PHASE 2 — VERIFIED (`64aa091`)
- Built Adjoint convex `L-BFGS-B` solver, Bayesian Fisher D-Optimal sensor optimizer, and 3-tier scientific validation (`10/10` tests).

### PHASE 3 — VERIFIED
- Built `backend/api/schemas.py` (strict Pydantic v2 + finite-float validation), `backend/api/service.py` (deterministic warm disk cache + linear PDE local/bg decomposition + Wind-Aware Site Audit + nested Fisher `K=1..15` lookup), `backend/api/main.py` (CORS, lifespan warm cache, safe exception handler, 6 endpoints), and `backend/tests/test_api.py`.
- Verified (all exit `0`): `ruff check backend`, `mypy backend` (`21` files), `pytest -q --tb=short backend/tests` (`16 passed`).
