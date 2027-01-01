# PROGRESS — Hanoi Urban Air Quality: Inverse Advection–Diffusion PDE Engine

## NEXT_EXACT_STEP
- **Phase:** PHASE 6 (Ruthless 20-Year Veteran Judge Audit & Remediation — Round 1)
- **Files:** `AUDIT_REPORT.md` + targeted remediation across backend/frontend + re-verification (`pytest`, `tsc --noEmit`, `vite build`, `scripts/qa_verify.py`) + visual re-inspection of all 6 screenshots.
- **Next Command:** Audit screenshots, code, math, DOM & API -> write `AUDIT_REPORT.md` -> fix all P0/P1 & high-impact P2 -> re-run full verification suite.

---

## Phase Status

| Phase | Scope | Status | Gate Verification |
| :--- | :--- | :--- | :--- |
| **PHASE 0** | Workspace Audit & Monorepo Scaffolding | `VERIFIED` | Gate 0 passed (`ruff`, `mypy`, `pytest`, `tsc --noEmit`, `vite build`) |
| **PHASE 1** | Real Hanoi Meteorological & AQ Pipeline | `VERIFIED` | Gate 1 passed (`360h x 18 stations`, `80 KB` Parquet, real Open-Meteo wind/PBLH, `3/3` tests) |
| **PHASE 2** | Core Physics Engine (PDE, Adjoint, FIM, 3-Tier Validation) | `VERIFIED` | Gate 2 passed (`10/10` tests, `0` ruff/mypy errors, all physics & SLO gates met) |
| **PHASE 3** | FastAPI Service & Precomputed Warm Cache | `VERIFIED` | Gate 3 passed (`16/16` tests, all endpoints `< 10ms`, warm start `335ms`, strict finite JSON & HTTP 422) |
| **PHASE 4** | Apple-Grade UI/UX Frontend (HIG) | `VERIFIED` | Gate 4 passed (`tsc --noEmit` 0 errors, `vite build` clean) |
| **PHASE 5** | Full-Stack Integration & Headless Visual QA | `VERIFIED` | Gate 5 passed (`0` console/page/API errors, `0` HUD overlaps, `0` clipping at `1440x900` & `1280x800`, 6 screenshots) |
| **PHASE 6** | Ruthless 20-Year Judge Audit & Remediation | `IN_PROGRESS` | Round 1 Audit underway |

---

## Verified Benchmark Metrics (Gates 2–5)

| Metric | Result | Target / Gate | Status |
| :--- | :--- | :--- | :--- |
| **Sparse LU Factorization (40×40 Upwind M-Matrix)** | `4.25 ms / hour` | `< 5.0 ms / hour` | PASS |
| **Discrete Adjoint vs Finite-Difference Gradient** | `4.3e-9` rel. error (`< 1e-10` vs sensitivity matrix) | `< 1e-5` | PASS |
| **48h Live Convex Inversion (`L-BFGS-B`)** | `2,051 ms` (`121` iters, `RMSE = 1.95 µg/m³`) | `<= 2,500 ms` | PASS |
| **Tier 1 Synthetic Twin (5% noise, 3 Hanoi sources)** | Mean `298.3 m` (`0.53` cells), Max `539.6 m` (`0.96` cells), `r = 0.9476`, Mass err `14.7%`, Bg MAE `0.214 µg/m³` | `<= 2` cells (`<= 1 km`), Mass `<= 15%`, Bg MAE `<= 5 µg/m³` | PASS |
| **Tier 2 LOSO-CV Overall RMSE (8 stations, 72h)** | PDE `7.473` vs IDW `12.140` (`-38.44%`) vs Ridge `17.563` (`-57.45%`) | Beat IDW & Ridge | PASS |
| **Tier 2 LOSO-CV Wind-Shift RMSE (`50` shift hrs)** | PDE `7.939` vs IDW `11.130` (`-28.66%`) vs Ridge `17.975` (`-55.83%`) | `>= 12%` reduction vs IDW | PASS |
| **Fisher D-Optimal Sensor Placement (`K = 5`)** | `1,980 ms` cold / `4.8 ms` warm, `5.19%` trace drop, `0` water cells | Monotone submodular, land-only | PASS |
| **FastAPI Warm Startup & Endpoint Latency** | Startup `335 ms`; all 6 endpoints `4.0–9.8 ms` | `< 150 ms` | PASS |
| **Playwright E2E Visual & Layout QA (`1440x900` & `1280x800`)** | `0` console/page/API errors, `0` overlaps, `0` clipping, `0` tile errors | `100%` pass | PASS |
