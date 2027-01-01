# PROGRESS — Hanoi Urban Air Quality: Inverse Advection–Diffusion PDE Engine

## NEXT_EXACT_STEP
- **Phase:** PHASE 1 (Real Hanoi Meteorological & Air Quality Pipeline)
- **Files:** `backend/physics/grid.py` (UTM 48N 40x40 projection needed by ingestion & physics), `backend/ingestion/qc.py` (4-rule QC pipeline), `backend/ingestion/fetch_hanoi.py` (Open-Meteo + OpenAQ + physically consistent Hanoi Benchmark Twin fallback + DuckDB/Parquet persistence)
- **Next Command:** `python3 -m backend.ingestion.fetch_hanoi && pytest -q --tb=short backend/tests/test_ingestion.py`

---

## Phase Status

| Phase | Scope | Status | Gate Verification |
| :--- | :--- | :--- | :--- |
| **PHASE 0** | Workspace Audit & Monorepo Scaffolding | `VERIFIED` | Gate 0 passed (`ruff`, `mypy`, `pytest`, `tsc --noEmit`, `vite build`) |
| **PHASE 1** | Real Hanoi Meteorological & AQ Pipeline | `IN_PROGRESS` | Pending Gate 1 |
| **PHASE 2** | Core Physics Engine (PDE, Adjoint, FIM, 3-Tier Validation) | `TODO` | Pending Gate 2 |
| **PHASE 3** | FastAPI Service & Precomputed Warm Cache | `TODO` (Next Session) | Out of scope for current checkpoint |
| **PHASE 4** | Apple-Grade UI/UX Frontend (HIG) | `TODO` (Next Session) | Out of scope for current checkpoint |
| **PHASE 5** | Full-Stack Integration & Headless Visual QA | `TODO` (Next Session) | Out of scope for current checkpoint |

---

## Execution Log

### PHASE 0 — VERIFIED
- Archived legacy repo (`Air Sensor Control System`) at local tag `archive/legacy-air-sensor-control` (`cc79684`).
- Replaced repository with clean `backend/` + `frontend/` + `data/` + `artifacts/qa/` monorepo.
- Commands verified (all exit `0`):
  - `python3 --version` -> `Python 3.12.16`
  - `node --version` -> `v22.23.5`
  - `ruff check backend` -> `All checks passed!`
  - `mypy backend` -> `Success: no issues found in 8 source files`
  - `pytest -q --tb=short backend/tests/test_health.py` -> `1 passed`
  - `npm --prefix frontend run build` (`tsc --noEmit && vite build`) -> built in `754ms`
