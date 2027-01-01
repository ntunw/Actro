# PROGRESS — Hanoi Urban Air Quality: Inverse Advection–Diffusion PDE Engine

## NEXT_EXACT_STEP
- **Phase:** PHASE 5 (Full-Stack Integration & Automated Visual QA)
- **Files to implement:** `scripts/qa_verify.mjs` (Playwright multi-viewport QA at `1440x900` & `1280x800`, 0 console/page/network errors, DOM overlap & clipping checks, 6 screenshots in `artifacts/qa/`).
- **Next Command:** Launch FastAPI + Vite preview, run `node scripts/qa_verify.mjs`, inspect screenshots, tear down servers.

---

## Phase Status

| Phase | Scope | Status | Gate Verification |
| :--- | :--- | :--- | :--- |
| **PHASE 0** | Workspace Audit & Monorepo Scaffolding | `VERIFIED` | Gate 0 passed (`ruff`, `mypy`, `pytest`, `tsc --noEmit`, `vite build`) |
| **PHASE 1** | Real Hanoi Meteorological & AQ Pipeline | `VERIFIED` | Gate 1 passed (`360h x 18 stations`, `80 KB` Parquet, real Open-Meteo wind/PBLH, `3/3` tests) |
| **PHASE 2** | Core Physics Engine (PDE, Adjoint, FIM, 3-Tier Validation) | `VERIFIED` | Gate 2 passed (`10/10` tests, `0` ruff/mypy errors, all physics & SLO gates met) |
| **PHASE 3** | FastAPI Service & Precomputed Warm Cache | `VERIFIED` | Gate 3 passed (`16/16` tests, all endpoints `< 10ms`, warm start `335ms`, strict finite JSON & HTTP 422) |
| **PHASE 4** | Apple-Grade UI/UX Frontend (HIG) | `VERIFIED` | Gate 4 passed (`tsc --noEmit` 0 errors, `vite build` clean) |
| **PHASE 5** | Full-Stack Integration & Headless Visual QA | `IN_PROGRESS` | Pending Gate 5 |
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

### PHASE 0–3 — VERIFIED (`6661a67`, `6f0f07a`, `64aa091`, `70f0072`)
- Monorepo scaffold, real Open-Meteo meteorology + Hanoi snapshot, Upwind M-matrix PDE + Adjoint convex solver + Fisher placement + 3-tier validation, FastAPI warm-cached service (`16/16` backend tests).

### PHASE 4 — VERIFIED
- Crafted full-bleed Apple HIG interface in `frontend/` using Vite + React 18 + strict TypeScript + Tailwind CSS v4 + MapLibre GL + Deck.gl (2D layers only) + Recharts + Lucide + Framer Motion.
- Built `HanoiMap.tsx`, `TopBar.tsx`, `InspectorSheet.tsx` (Overview, Wind-Aware Site Audit, Fisher Sensor controls), `TimelinePill.tsx`, `ValidationModal.tsx`, and `App.tsx` with `AbortController` request cancellation and client-side hourly caching.
- Verified: `npm --prefix frontend run typecheck && npm --prefix frontend run build` -> exit `0`.
