"""Bayesian Optimal Sensor Placement via Fisher Information Matrix (FIM) & D-Optimality.

Implements RFC-2026-01 Section 5:
  - Prior precision matrix Gamma_0 = alpha_2 * L^T L + eps_0 * I
  - Fisher Information Matrix F(S) = Gamma_0 + (1/sigma^2) sum_{m in S} G_m^T G_m
  - Greedy monotone-submodular D-Optimality accelerated via Matrix Determinant Lemma
    and rank-T Sherman-Morrison-Woodbury covariance updates (< 1s for K=10 on 40x40 grid)
  - Excludes water bodies (Red River, West Lake) and enforces minimum sensor separation
"""

from __future__ import annotations

import time
from dataclasses import dataclass

import numpy as np
import pandas as pd
import scipy.linalg as la

from backend.config import settings
from backend.physics.grid import HanoiGrid
from backend.physics.pde_solver import (
    HourPDEOperator,
    build_spatial_gradient_operator,
    diurnal_factor,
)


@dataclass(frozen=True)
class RecommendedSensor:
    """Single Fisher-optimal candidate sensor placement recommendation."""

    rank: int
    cell_index: int
    grid_i: int
    grid_j: int
    lat: float
    lon: float
    district: str
    marginal_fisher_gain: float
    cumulative_logdet_gain: float
    cumulative_uncertainty_reduction_pct: float


@dataclass
class SensorOptimizationResult:
    """Output of greedy D-Optimal Fisher Information sensor placement."""

    budget_k: int
    n_existing_stations: int
    n_wind_regimes: int
    n_candidates_evaluated: int
    baseline_trace_uncertainty: float
    final_trace_uncertainty: float
    total_uncertainty_reduction_pct: float
    solve_time_ms: float
    recommendations: list[RecommendedSensor]
    fisher_gain_curve: list[dict[str, float]]
    posterior_std_map: np.ndarray  # shape (N,), sqrt(diag(Sigma_post))
    per_step_std_maps: list[np.ndarray]  # k=0..budget_k posterior std maps


def select_representative_wind_hours(
    meteo_df: pd.DataFrame,
    n_regimes: int = 12,
) -> pd.DataFrame:
    """Sample representative hours spanning distinct wind-direction sectors across the dataset."""
    valid = meteo_df[meteo_df["wind_speed_ms"] >= settings.calm_wind_threshold_ms].copy()
    if len(valid) < n_regimes:
        valid = meteo_df.copy()

    sector_width = 360.0 / max(n_regimes, 1)
    valid["_sector"] = (valid["wind_direction_deg"] // sector_width).astype(int) % n_regimes

    picked_indices: list[int] = []
    for sec in range(n_regimes):
        sec_df = valid[valid["_sector"] == sec]
        if len(sec_df) > 0:
            # Pick median-speed hour in this wind sector for stability
            med_spd = float(sec_df["wind_speed_ms"].median())
            best_idx = int((sec_df["wind_speed_ms"] - med_spd).abs().idxmin())
            picked_indices.append(best_idx)

    # Top up uniformly if some wind sectors had zero observations
    if len(picked_indices) < min(n_regimes, len(valid)):
        remaining = valid.drop(index=picked_indices)
        needed = min(n_regimes, len(valid)) - len(picked_indices)
        step_idx = np.linspace(0, len(remaining) - 1, needed, dtype=int)
        picked_indices.extend(remaining.iloc[step_idx].index.tolist())

    return meteo_df.loc[sorted(set(picked_indices))].reset_index(drop=True)


def optimize_sensor_placement(
    grid: HanoiGrid,
    existing_stations_df: pd.DataFrame,
    meteo_df: pd.DataFrame,
    budget_k: int = 5,
    exclude_water: bool = True,
    candidate_stride: int = 2,
    min_spacing_m: float = 1500.0,
    n_wind_regimes: int = 12,
    noise_sigma: float = 5.0,
    prior_smooth: float = 1.0,
    prior_eps: float = 0.05,
) -> SensorOptimizationResult:
    """Compute top-K D-Optimal new sensor coordinates in Hanoi via Fisher Information Matrix."""
    if budget_k < 1 or budget_k > 25:
        raise ValueError("budget_k must be between 1 and 25")

    t_start = time.perf_counter()
    n_cells = grid.n_cells

    # 1. Sample representative seasonal/hourly wind regimes
    rep_meteo = select_representative_wind_hours(meteo_df, n_regimes=n_wind_regimes)
    t_regimes = len(rep_meteo)

    # 2. Build candidate land cell mask (strided subgrid covering full Hanoi domain cleanly)
    water = grid.water_mask() if exclude_water else np.zeros(n_cells, dtype=bool)
    ex_x = existing_stations_df["utm_x"].to_numpy(dtype=np.float64)
    ex_y = existing_stations_df["utm_y"].to_numpy(dtype=np.float64)

    candidate_cells: list[int] = []
    min_sep_sq = min_spacing_m**2
    for j in range(1, grid.ny - 1, max(1, candidate_stride)):
        for i in range(1, grid.nx - 1, max(1, candidate_stride)):
            k = grid.idx(i, j)
            if water[k]:
                continue
            if len(ex_x) > 0:
                d2 = (grid.cell_x[k] - ex_x) ** 2 + (grid.cell_y[k] - ex_y) ** 2
                if float(np.min(d2)) < min_sep_sq:
                    continue
            candidate_cells.append(k)

    if len(candidate_cells) < budget_k:
        # Relax stride to 1 if heavily constrained
        candidate_cells = [k for k in range(n_cells) if not water[k]]

    n_cand = len(candidate_cells)
    cand_arr = np.array(candidate_cells, dtype=np.int64)

    # 3. Build existing-station H_0 and candidate unit-selector matrix E_cand
    h_existing = grid.build_observation_matrix(
        existing_stations_df["lat"].to_numpy(dtype=np.float64),
        existing_stations_df["lon"].to_numpy(dtype=np.float64),
    )
    h_ex_t = h_existing.T.toarray()  # (N, M_0)

    e_cand = np.zeros((n_cells, n_cand), dtype=np.float64)
    e_cand[cand_arr, np.arange(n_cand)] = 1.0

    # 4. Assemble Fisher Information Matrix F_0 and candidate sensitivity tensor G_cand (C, T, N)
    l_op = build_spatial_gradient_operator(grid.nx, grid.ny)
    f_mat = (prior_smooth * (l_op.T @ l_op)).toarray()
    f_mat[np.diag_indices(n_cells)] += prior_eps

    inv_var = 1.0 / (float(noise_sigma) ** 2)
    g_cand = np.empty((n_cand, t_regimes, n_cells), dtype=np.float64)

    for t_idx, row in rep_meteo.iterrows():
        ts = pd.Timestamp(row["ts_utc"])
        op = HourPDEOperator.from_meteorology(
            nx=grid.nx,
            ny=grid.ny,
            dx=grid.dx,
            dy=grid.dy,
            u=float(row["wind_u_ms"]),
            v=float(row["wind_v_ms"]),
            pblh_m=float(row["pblh_m"]),
            precip_mm_h=float(row["precip_mm"]),
            diurnal_phi=diurnal_factor(ts.hour),
        )
        scale = op.diurnal_phi / op.pblh_m

        if h_ex_t.shape[1] > 0:
            psi_ex = np.asarray(op.lu.solve(h_ex_t, trans="T"), dtype=np.float64)
            g_ex_t = (scale * psi_ex).T  # (M_0, N)
            f_mat += inv_var * (g_ex_t.T @ g_ex_t)

        # Batch adjoint solve for all candidate cells at regime t
        psi_cand = np.asarray(op.lu.solve(e_cand, trans="T"), dtype=np.float64)  # (N, C)
        g_cand[:, int(t_idx), :] = (scale * psi_cand).T

    # 5. Invert F_0 once via Cholesky -> initial posterior covariance Sigma_post (N, N)
    f_mat = 0.5 * (f_mat + f_mat.T)
    cho_f = la.cho_factor(f_mat, lower=True, check_finite=False)
    sigma_post = la.cho_solve(cho_f, np.eye(n_cells, dtype=np.float64), check_finite=False)
    sigma_post = 0.5 * (sigma_post + sigma_post.T)

    baseline_trace = float(np.trace(sigma_post))

    # Precompute V_all = G_cand @ Sigma_post in one BLAS GEMM: shape (C, T, N)
    g_flat = g_cand.reshape(n_cand * t_regimes, n_cells)
    v_all = (g_flat @ sigma_post).reshape(n_cand, t_regimes, n_cells)

    # 6. Accelerated Greedy D-Optimal selection using Matrix Determinant Lemma + rank-T SMW
    available = np.ones(n_cand, dtype=bool)
    eye_t = np.eye(t_regimes, dtype=np.float64)

    recommendations: list[RecommendedSensor] = []
    gain_curve: list[dict[str, float]] = [
        {
            "k": 0.0,
            "cumulative_logdet_gain": 0.0,
            "uncertainty_reduction_pct": 0.0,
            "trace_uncertainty": round(baseline_trace, 4),
        }
    ]
    cumulative_logdet = 0.0
    current_trace = baseline_trace
    per_step_std_maps: list[np.ndarray] = [
        np.sqrt(np.maximum(np.diag(sigma_post), 0.0)).copy()
    ]

    for step in range(1, budget_k + 1):
        best_c = -1
        best_gain = -1.0
        best_m_mat: np.ndarray | None = None

        for c_idx in range(n_cand):
            if not available[c_idx]:
                continue
            # M_c = I_T + (1/sigma^2) V_c G_c^T  (tiny T x T SPD matrix)
            m_mat = eye_t + inv_var * (v_all[c_idx] @ g_cand[c_idx].T)
            sign, logdet = np.linalg.slogdet(m_mat)
            gain = float(logdet) if sign > 0 else -1.0
            if gain > best_gain:
                best_gain = gain
                best_c = c_idx
                best_m_mat = m_mat

        if best_c < 0 or best_m_mat is None or best_gain <= 0.0:
            break

        # Rank-T Sherman-Morrison-Woodbury update:
        # Sigma_new = Sigma - W^T W, where W = (1/sigma) L_M^{-1} V_{best}
        best_m_sym = 0.5 * (best_m_mat + best_m_mat.T)
        l_m = la.cholesky(best_m_sym, lower=True, check_finite=False)
        w_mat = la.solve_triangular(l_m, v_all[best_c], lower=True, check_finite=False) / float(noise_sigma)

        # Update Sigma_post and trace
        trace_drop = float(np.sum(w_mat * w_mat))
        sigma_post -= w_mat.T @ w_mat
        sigma_post = 0.5 * (sigma_post + sigma_post.T)
        current_trace = max(1e-9, current_trace - trace_drop)
        cumulative_logdet += best_gain
        reduction_pct = 100.0 * max(0.0, (baseline_trace - current_trace) / max(baseline_trace, 1e-12))
        per_step_std_maps.append(np.sqrt(np.maximum(np.diag(sigma_post), 0.0)).copy())

        # Rank-T update of V_all for all remaining candidates: V_m <- V_m - (G_m W^T) W
        gw = np.einsum("ctn,kn->ctk", g_cand, w_mat, optimize=True)
        v_all -= np.einsum("ctk,kn->ctn", gw, w_mat, optimize=True)

        # Mark chosen cell and nearby cells within min_spacing_m unavailable
        chosen_cell = int(cand_arr[best_c])
        available[best_c] = False
        cx, cy = float(grid.cell_x[chosen_cell]), float(grid.cell_y[chosen_cell])
        d2_cand = (grid.cell_x[cand_arr] - cx) ** 2 + (grid.cell_y[cand_arr] - cy) ** 2
        available[d2_cand < min_sep_sq] = False

        gi, gj = grid.ij_from_idx(chosen_cell)
        lat = float(grid.cell_lat[chosen_cell])
        lon = float(grid.cell_lon[chosen_cell])
        recommendations.append(
            RecommendedSensor(
                rank=step,
                cell_index=chosen_cell,
                grid_i=gi,
                grid_j=gj,
                lat=round(lat, 6),
                lon=round(lon, 6),
                district=grid.nearest_district(lat, lon),
                marginal_fisher_gain=round(best_gain, 4),
                cumulative_logdet_gain=round(cumulative_logdet, 4),
                cumulative_uncertainty_reduction_pct=round(reduction_pct, 2),
            )
        )
        gain_curve.append(
            {
                "k": float(step),
                "cumulative_logdet_gain": round(cumulative_logdet, 4),
                "uncertainty_reduction_pct": round(reduction_pct, 2),
                "trace_uncertainty": round(current_trace, 4),
            }
        )

    posterior_std = np.sqrt(np.maximum(np.diag(sigma_post), 0.0))
    solve_time_ms = (time.perf_counter() - t_start) * 1000.0
    final_reduction_pct = 100.0 * max(0.0, (baseline_trace - current_trace) / max(baseline_trace, 1e-12))

    return SensorOptimizationResult(
        budget_k=budget_k,
        n_existing_stations=len(existing_stations_df),
        n_wind_regimes=t_regimes,
        n_candidates_evaluated=n_cand,
        baseline_trace_uncertainty=round(baseline_trace, 4),
        final_trace_uncertainty=round(current_trace, 4),
        total_uncertainty_reduction_pct=round(final_reduction_pct, 2),
        solve_time_ms=round(solve_time_ms, 2),
        recommendations=recommendations,
        fisher_gain_curve=gain_curve,
        posterior_std_map=posterior_std,
        per_step_std_maps=per_step_std_maps,
    )
