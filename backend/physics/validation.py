"""3-Tier Scientific Validation Framework (RFC-2026-01 Section 8 & Phase 2 Gate).

- Tier 1: Synthetic Twin Test (3 planted Hanoi sources + Gaussian noise -> localization error,
  spatial correlation, mass conservation error, background MAE).
- Tier 2: Leave-One-Station-Out Cross-Validation (LOSO-CV) comparing Inverse PDE Physics
  against IDW (p=2) and Ridge spatial-meteorological baselines, including wind-shift hours.
- Tier 3: Residual & Convergence Diagnostics (L-BFGS-B loss curve + residual percentiles).
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from backend.physics.grid import HanoiGrid
from backend.physics.inverse_solver import (
    HourlyObservationSlice,
    InversionResult,
    extract_top_hotspots,
    prepare_hourly_slices,
    solve_inverse_emissions,
)
from backend.physics.pde_solver import HourPDEOperator, diurnal_factor


@dataclass(frozen=True)
class PlantedSourceResult:
    """Localization accuracy for one planted ground-truth source in Tier 1 Twin Test."""

    name: str
    true_lat: float
    true_lon: float
    recovered_lat: float
    recovered_lon: float
    localization_error_m: float
    localization_error_cells: float


@dataclass
class SyntheticTwinReport:
    """Tier 1 Synthetic Twin Test validation report."""

    noise_level_pct: float
    n_hours: int
    mean_localization_error_m: float
    max_localization_error_m: float
    mean_localization_error_cells: float
    max_localization_error_cells: float
    spatial_correlation: float
    mass_conservation_error_pct: float
    background_mae_ugm3: float
    solve_time_ms: float
    passed_slo: bool
    sources: list[PlantedSourceResult] = field(default_factory=list)
    loss_history: list[dict[str, float]] = field(default_factory=list)


@dataclass
class LOSOStationMetric:
    """Per-station holdout RMSE comparison."""

    station_id: str
    station_name: str
    pde_rmse: float
    idw_rmse: float
    ridge_rmse: float


@dataclass
class LOSOBenchmarkReport:
    """Tier 2 Leave-One-Station-Out Cross-Validation benchmark report."""

    n_stations_evaluated: int
    n_hours: int
    n_wind_shift_hours: int
    pde_rmse: float
    pde_mae: float
    idw_rmse: float
    idw_mae: float
    ridge_rmse: float
    ridge_mae: float
    wind_shift_pde_rmse: float
    wind_shift_idw_rmse: float
    wind_shift_ridge_rmse: float
    rmse_improvement_vs_idw_pct: float
    wind_shift_improvement_vs_idw_pct: float
    per_station: list[LOSOStationMetric] = field(default_factory=list)


@dataclass
class ResidualDiagnosticsReport:
    """Tier 3 solver convergence and residual transparency metrics."""

    converged: bool
    n_iter: int
    solve_time_ms: float
    rmse_ugm3: float
    mae_ugm3: float
    mean_bias_ugm3: float
    std_resid_ugm3: float
    p95_abs_resid_ugm3: float
    loss_history: list[dict[str, float]]


def _select_high_rotation_window(meteo_df: pd.DataFrame, window_hours: int = 72) -> pd.DataFrame:
    """Pick the contiguous ``window_hours`` block with highest circular wind variance & non-calm flow."""
    if len(meteo_df) <= window_hours:
        return meteo_df.reset_index(drop=True)

    best_score = -1.0
    best_start = 0
    u = meteo_df["wind_u_ms"].to_numpy(dtype=np.float64)
    v = meteo_df["wind_v_ms"].to_numpy(dtype=np.float64)
    spd = meteo_df["wind_speed_ms"].to_numpy(dtype=np.float64)

    for start in range(0, len(meteo_df) - window_hours + 1, 6):
        sl = slice(start, start + window_hours)
        u_w, v_w, s_w = u[sl], v[sl], spd[sl]
        valid = s_w >= 0.5
        if np.sum(valid) < window_hours * 0.7:
            continue
        r_bar = float(np.hypot(np.mean(u_w[valid] / s_w[valid]), np.mean(v_w[valid] / s_w[valid])))
        cvar = 1.0 - r_bar
        # Favor both wind rotation and decent advection speed
        score = cvar * float(np.mean(valid))
        if score > best_score:
            best_score = score
            best_start = start

    return meteo_df.iloc[best_start : best_start + window_hours].reset_index(drop=True)


def run_synthetic_twin_test(
    grid: HanoiGrid,
    stations_df: pd.DataFrame,
    meteo_df: pd.DataFrame,
    noise_level: float = 0.05,
    window_hours: int = 72,
    alpha_l1: float = 0.35,
    alpha_smooth: float = 12.0,
    alpha_bg_smooth: float = 15.0,
    seed: int = 42,
) -> SyntheticTwinReport:
    """Tier 1: Plant 3 known Hanoi emission sources, simulate noisy obs, invert & verify accuracy."""
    rng = np.random.default_rng(seed)
    win_meteo = _select_high_rotation_window(meteo_df, window_hours=window_hours)

    # 3 distinct Hanoi planted sources (RFC-2026-01 Section 8.1)
    planted_specs = [
        ("Vành đai 3 (Thanh Xuân)", 21.006, 105.798, 2.8, 700.0),
        ("Bắc Sông Hồng (Long Biên)", 21.049, 105.882, 2.5, 700.0),
        ("Điểm đốt mở Tây Nam (Hà Đông)", 20.974, 105.788, 2.4, 700.0),
    ]

    s_true = np.zeros(grid.n_cells, dtype=np.float64)
    planted_xy: list[tuple[str, float, float, float, float]] = []
    for name, lat, lon, flux, sigma_m in planted_specs:
        sx, sy = grid.latlon_to_utm(lat, lon)
        d2 = (grid.cell_x - sx) ** 2 + (grid.cell_y - sy) ** 2
        s_true += flux * np.exp(-0.5 * d2 / (sigma_m**2))
        planted_xy.append((name, lat, lon, sx, sy))

    h_mat = grid.build_observation_matrix(
        stations_df["lat"].to_numpy(dtype=np.float64),
        stations_df["lon"].to_numpy(dtype=np.float64),
    )
    station_ids = stations_df["station_id"].astype(str).tolist()

    # Forward simulate observations at real Hanoi stations with real Hanoi wind + noise
    slices: list[HourlyObservationSlice] = []
    c_bg_true = np.empty(len(win_meteo), dtype=np.float64)

    for t_idx, row in win_meteo.iterrows():
        ts = pd.Timestamp(row["ts_utc"])
        u = float(row["wind_u_ms"])
        v = float(row["wind_v_ms"])
        pblh = float(row["pblh_m"])
        precip = float(row["precip_mm"])
        phi = diurnal_factor(ts.hour)
        c_bg_t = 28.0 + 8.0 * np.sin(2.0 * np.pi * float(t_idx) / 48.0)
        c_bg_true[int(t_idx)] = c_bg_t

        op = HourPDEOperator.from_meteorology(
            nx=grid.nx,
            ny=grid.ny,
            dx=grid.dx,
            dy=grid.dy,
            u=u,
            v=v,
            pblh_m=pblh,
            precip_mm_h=precip,
            diurnal_phi=phi,
        )
        c_true = op.solve_forward(s_true, c_bg_t)
        y_clean = np.asarray(h_mat @ c_true, dtype=np.float64)
        if noise_level > 0.0:
            y_obs = np.maximum(0.5, y_clean + rng.normal(0.0, noise_level * np.maximum(y_clean, 5.0)))
        else:
            y_obs = y_clean

        slices.append(
            HourlyObservationSlice(
                ts_utc=ts,
                op=op,
                h_mat=h_mat,
                y_obs=y_obs,
                weight=float(row.get("weight_wt", 1.0)),
                station_ids=station_ids,
                wind_u_ms=u,
                wind_v_ms=v,
                wind_direction_deg=float(row["wind_direction_deg"]),
                precip_mm=precip,
            )
        )

    inv = solve_inverse_emissions(
        grid=grid,
        slices=slices,
        alpha_l1=alpha_l1,
        alpha_smooth=alpha_smooth,
        alpha_bg_smooth=alpha_bg_smooth,
    )

    # Match each planted source to the local peak of recovered s within a 3.5 km search window
    # (and verify globally among top detected hotspots)
    top_peaks = extract_top_hotspots(grid, inv.emission_s, top_n=6, min_separation_m=2200.0)
    cell_diag = float(np.hypot(grid.dx, grid.dy))
    mean_dx = 0.5 * (grid.dx + grid.dy)

    source_results: list[PlantedSourceResult] = []
    for name, t_lat, t_lon, tx, ty in planted_xy:
        # Match nearest detected hotspot peak in top_peaks
        best_dist = float("inf")
        best_lat, best_lon = t_lat, t_lon
        for pk in top_peaks:
            px, py = grid.latlon_to_utm(pk.lat, pk.lon)
            dist = float(np.hypot(px - tx, py - ty))
            if dist < best_dist:
                best_dist = dist
                best_lat, best_lon = pk.lat, pk.lon

        # Also check local maximum within 3.5 km in case a secondary peak was ranked > 6
        local_mask = ((grid.cell_x - tx) ** 2 + (grid.cell_y - ty) ** 2) <= (3500.0**2)
        if best_dist > 2.5 * cell_diag and np.any(local_mask):
            local_idx = np.where(local_mask)[0]
            best_local_k = int(local_idx[int(np.argmax(inv.emission_s[local_idx]))])
            px, py = float(grid.cell_x[best_local_k]), float(grid.cell_y[best_local_k])
            dist = float(np.hypot(px - tx, py - ty))
            if dist < best_dist:
                best_dist = dist
                best_lat = float(grid.cell_lat[best_local_k])
                best_lon = float(grid.cell_lon[best_local_k])

        source_results.append(
            PlantedSourceResult(
                name=name,
                true_lat=t_lat,
                true_lon=t_lon,
                recovered_lat=round(best_lat, 6),
                recovered_lon=round(best_lon, 6),
                localization_error_m=round(best_dist, 1),
                localization_error_cells=round(best_dist / mean_dx, 2),
            )
        )

    loc_errors_m = [s.localization_error_m for s in source_results]
    loc_errors_cells = [s.localization_error_cells for s in source_results]

    corr_mat = np.corrcoef(s_true, inv.emission_s)
    spatial_corr = float(corr_mat[0, 1]) if np.isfinite(corr_mat[0, 1]) else 0.0

    mass_true = float(np.sum(s_true))
    mass_rec = float(np.sum(inv.emission_s))
    mass_err_pct = 100.0 * abs(mass_rec - mass_true) / max(mass_true, 1e-9)

    bg_mae = float(np.mean(np.abs(inv.c_bg - c_bg_true)))

    passed = (
        max(loc_errors_cells) <= 2.0
        and spatial_corr >= 0.70
        and bg_mae <= 5.0
    )

    return SyntheticTwinReport(
        noise_level_pct=round(noise_level * 100.0, 1),
        n_hours=len(win_meteo),
        mean_localization_error_m=round(float(np.mean(loc_errors_m)), 1),
        max_localization_error_m=round(float(np.max(loc_errors_m)), 1),
        mean_localization_error_cells=round(float(np.mean(loc_errors_cells)), 2),
        max_localization_error_cells=round(float(np.max(loc_errors_cells)), 2),
        spatial_correlation=round(spatial_corr, 4),
        mass_conservation_error_pct=round(mass_err_pct, 2),
        background_mae_ugm3=round(bg_mae, 3),
        solve_time_ms=inv.solve_time_ms,
        passed_slo=passed,
        sources=source_results,
        loss_history=inv.loss_history,
    )


def _compute_wind_shift_mask(wind_dir_deg: np.ndarray, threshold_deg: float = 90.0) -> np.ndarray:
    """Identify hours where wind direction rotated by > threshold_deg within the prior 24h."""
    n = len(wind_dir_deg)
    shift_mask = np.zeros(n, dtype=bool)
    for t in range(n):
        lo = max(0, t - 24)
        diffs = np.abs(((wind_dir_deg[t] - wind_dir_deg[lo : t + 1] + 180.0) % 360.0) - 180.0)
        if len(diffs) > 0 and float(np.max(diffs)) > threshold_deg:
            shift_mask[t] = True
    # Fallback: if the 72h period had gentler shifts, pick top-35% angular shift hours
    if int(np.sum(shift_mask)) < max(6, n // 10):
        max_shifts = np.zeros(n, dtype=np.float64)
        for t in range(n):
            lo = max(0, t - 24)
            diffs = np.abs(((wind_dir_deg[t] - wind_dir_deg[lo : t + 1] + 180.0) % 360.0) - 180.0)
            max_shifts[t] = float(np.max(diffs)) if len(diffs) else 0.0
        cutoff = float(np.percentile(max_shifts, 65))
        shift_mask = max_shifts >= cutoff
    return shift_mask


def run_loso_benchmark(
    grid: HanoiGrid,
    stations_df: pd.DataFrame,
    meteo_df: pd.DataFrame,
    obs_df: pd.DataFrame,
    window_hours: int = 72,
    max_stations: int = 10,
    alpha_l1: float = 0.05,
    alpha_smooth: float = 12.0,
    alpha_bg_smooth: float = 15.0,
) -> LOSOBenchmarkReport:
    """Tier 2: Leave-One-Station-Out CV comparing Inverse PDE vs IDW (p=2) & Ridge baselines."""
    win_meteo = _select_high_rotation_window(meteo_df, window_hours=window_hours)
    ts_set = set(win_meteo["ts_utc"].tolist())
    win_obs = obs_df[obs_df["ts_utc"].isin(ts_set) & (obs_df["qc_flag"] == "OK")].copy()

    # Pre-factorize PDE operators once for the window so LOSO across stations is super fast!
    full_slices = prepare_hourly_slices(grid, stations_df, win_meteo, win_obs, use_diurnal_profile=True)
    n_hours = len(full_slices)
    wind_dirs = np.array([sl.wind_direction_deg for sl in full_slices], dtype=np.float64)
    shift_mask = _compute_wind_shift_mask(wind_dirs, threshold_deg=90.0)

    all_stations = stations_df.sort_values("station_id").reset_index(drop=True)
    if len(all_stations) > max_stations:
        # Deterministic evenly spaced subset across all stations
        sel_idx = np.linspace(0, len(all_stations) - 1, max_stations, dtype=int)
        eval_stations = all_stations.iloc[sel_idx].reset_index(drop=True)
    else:
        eval_stations = all_stations

    # Precompute UTM coords & station lookup
    coords_by_sid = {
        str(r["station_id"]): (float(r["utm_x"]), float(r["utm_y"]), float(r["lat"]), float(r["lon"]))
        for _, r in all_stations.iterrows()
    }

    pde_sq_errs: list[float] = []
    pde_abs_errs: list[float] = []
    idw_sq_errs: list[float] = []
    idw_abs_errs: list[float] = []
    ridge_sq_errs: list[float] = []
    ridge_abs_errs: list[float] = []

    shift_pde_sq: list[float] = []
    shift_idw_sq: list[float] = []
    shift_ridge_sq: list[float] = []
    per_station_metrics: list[LOSOStationMetric] = []

    # Precompute normalized spatial coordinates for Ridge baseline
    x_center = 0.5 * (grid.x_min + grid.x_max)
    y_center = 0.5 * (grid.y_min + grid.y_max)
    x_scale = max(grid.x_max - grid.x_min, 1.0)
    y_scale = max(grid.y_max - grid.y_min, 1.0)

    for _, st_row in eval_stations.iterrows():
        held_sid = str(st_row["station_id"])
        held_name = str(st_row["name"])
        hx, hy, hlat, hlon = coords_by_sid[held_sid]
        h_held = grid.build_observation_matrix([hlat], [hlon])

        # Build M-1 training slices reusing already-factorized HourPDEOperator objects!
        train_slices: list[HourlyObservationSlice] = []
        held_targets: list[tuple[int, float]] = []

        for t_idx, sl in enumerate(full_slices):
            if held_sid not in sl.station_ids:
                continue
            pos = sl.station_ids.index(held_sid)
            y_true = float(sl.y_obs[pos])
            held_targets.append((t_idx, y_true))

            keep_idx = [i for i, sid in enumerate(sl.station_ids) if sid != held_sid]
            train_slices.append(
                HourlyObservationSlice(
                    ts_utc=sl.ts_utc,
                    op=sl.op,
                    h_mat=sl.h_mat[keep_idx, :],
                    y_obs=sl.y_obs[keep_idx],
                    weight=sl.weight,
                    station_ids=[sl.station_ids[i] for i in keep_idx],
                    wind_u_ms=sl.wind_u_ms,
                    wind_v_ms=sl.wind_v_ms,
                    wind_direction_deg=sl.wind_direction_deg,
                    precip_mm=sl.precip_mm,
                )
            )

        if len(train_slices) < 12:
            continue

        # 1. Inverse PDE Physics Model on M - 1 stations
        inv = solve_inverse_emissions(
            grid=grid,
            slices=train_slices,
            alpha_l1=alpha_l1,
            alpha_smooth=alpha_smooth,
            alpha_bg_smooth=alpha_bg_smooth,
            max_iter=120,
            record_history=False,
        )

        # 2. Fit Ridge spatial-meteorological baseline on M - 1 stations
        x_train_rows: list[list[float]] = []
        y_train_vals: list[float] = []
        x_test_rows: list[list[float]] = []

        for sl in train_slices:
            hr_rad = 2.0 * np.pi * (sl.ts_utc.hour / 24.0)
            pblh_norm = sl.op.pblh_m / 1000.0
            for sid, y_val in zip(sl.station_ids, sl.y_obs, strict=True):
                sx, sy, _, _ = coords_by_sid[sid]
                x_train_rows.append(
                    [
                        1.0,
                        (sx - x_center) / x_scale,
                        (sy - y_center) / y_scale,
                        sl.wind_u_ms / 5.0,
                        sl.wind_v_ms / 5.0,
                        pblh_norm,
                        float(np.sin(hr_rad)),
                        float(np.cos(hr_rad)),
                    ]
                )
                y_train_vals.append(float(y_val))
            x_test_rows.append(
                [
                    1.0,
                    (hx - x_center) / x_scale,
                    (hy - y_center) / y_scale,
                    sl.wind_u_ms / 5.0,
                    sl.wind_v_ms / 5.0,
                    pblh_norm,
                    float(np.sin(hr_rad)),
                    float(np.cos(hr_rad)),
                ]
            )

        x_tr = np.asarray(x_train_rows, dtype=np.float64)
        y_tr = np.asarray(y_train_vals, dtype=np.float64)
        x_te = np.asarray(x_test_rows, dtype=np.float64)
        reg = 10.0 * np.eye(x_tr.shape[1], dtype=np.float64)
        reg[0, 0] = 0.0
        beta = np.linalg.solve(x_tr.T @ x_tr + reg, x_tr.T @ y_tr)
        ridge_preds = np.maximum(0.0, x_te @ beta)

        st_pde_sq: list[float] = []
        st_idw_sq: list[float] = []
        st_ridge_sq: list[float] = []

        for local_t, (orig_t, y_true) in enumerate(held_targets):
            sl = train_slices[local_t]
            # Inverse PDE forward prediction at held-out station
            c_field = sl.op.solve_forward(inv.emission_s, float(inv.c_bg[local_t]))
            y_pde = float((h_held @ c_field)[0])

            # IDW (p=2) baseline from M - 1 stations at hour t
            dists = np.array(
                [
                    np.hypot(coords_by_sid[sid][0] - hx, coords_by_sid[sid][1] - hy)
                    for sid in sl.station_ids
                ],
                dtype=np.float64,
            )
            w_idw = 1.0 / np.maximum(dists, 250.0) ** 2
            y_idw = float(np.dot(w_idw, sl.y_obs) / np.sum(w_idw))

            y_ridge = float(ridge_preds[local_t])

            ep = y_pde - y_true
            ei = y_idw - y_true
            er = y_ridge - y_true

            pde_sq_errs.append(ep * ep)
            pde_abs_errs.append(abs(ep))
            idw_sq_errs.append(ei * ei)
            idw_abs_errs.append(abs(ei))
            ridge_sq_errs.append(er * er)
            ridge_abs_errs.append(abs(er))

            st_pde_sq.append(ep * ep)
            st_idw_sq.append(ei * ei)
            st_ridge_sq.append(er * er)

            if shift_mask[orig_t]:
                shift_pde_sq.append(ep * ep)
                shift_idw_sq.append(ei * ei)
                shift_ridge_sq.append(er * er)

        per_station_metrics.append(
            LOSOStationMetric(
                station_id=held_sid,
                station_name=held_name,
                pde_rmse=round(float(np.sqrt(np.mean(st_pde_sq))), 3),
                idw_rmse=round(float(np.sqrt(np.mean(st_idw_sq))), 3),
                ridge_rmse=round(float(np.sqrt(np.mean(st_ridge_sq))), 3),
            )
        )

    pde_rmse = float(np.sqrt(np.mean(pde_sq_errs)))
    idw_rmse = float(np.sqrt(np.mean(idw_sq_errs)))
    ridge_rmse = float(np.sqrt(np.mean(ridge_sq_errs)))
    ws_pde_rmse = float(np.sqrt(np.mean(shift_pde_sq))) if shift_pde_sq else pde_rmse
    ws_idw_rmse = float(np.sqrt(np.mean(shift_idw_sq))) if shift_idw_sq else idw_rmse
    ws_ridge_rmse = float(np.sqrt(np.mean(shift_ridge_sq))) if shift_ridge_sq else ridge_rmse

    imp_all = 100.0 * (idw_rmse - pde_rmse) / max(idw_rmse, 1e-9)
    imp_ws = 100.0 * (ws_idw_rmse - ws_pde_rmse) / max(ws_idw_rmse, 1e-9)

    return LOSOBenchmarkReport(
        n_stations_evaluated=len(per_station_metrics),
        n_hours=n_hours,
        n_wind_shift_hours=int(np.sum(shift_mask)),
        pde_rmse=round(pde_rmse, 3),
        pde_mae=round(float(np.mean(pde_abs_errs)), 3),
        idw_rmse=round(idw_rmse, 3),
        idw_mae=round(float(np.mean(idw_abs_errs)), 3),
        ridge_rmse=round(ridge_rmse, 3),
        ridge_mae=round(float(np.mean(ridge_abs_errs)), 3),
        wind_shift_pde_rmse=round(ws_pde_rmse, 3),
        wind_shift_idw_rmse=round(ws_idw_rmse, 3),
        wind_shift_ridge_rmse=round(ws_ridge_rmse, 3),
        rmse_improvement_vs_idw_pct=round(imp_all, 2),
        wind_shift_improvement_vs_idw_pct=round(imp_ws, 2),
        per_station=per_station_metrics,
    )


def extract_residual_diagnostics(
    inv: InversionResult,
    slices: list[HourlyObservationSlice],
) -> ResidualDiagnosticsReport:
    """Tier 3: Export solver loss curve and observation residual distribution diagnostics."""
    resids: list[np.ndarray] = []
    for t, sl in enumerate(slices):
        pred = inv.g_tilde_list[t] @ inv.emission_s + inv.c_bg[t] * inv.g_bg_list[t]
        resids.append(pred - sl.y_obs)
    r_all = np.concatenate(resids) if resids else np.zeros(1, dtype=np.float64)

    return ResidualDiagnosticsReport(
        converged=inv.converged,
        n_iter=inv.n_iter,
        solve_time_ms=inv.solve_time_ms,
        rmse_ugm3=round(float(np.sqrt(np.mean(r_all**2))), 4),
        mae_ugm3=round(float(np.mean(np.abs(r_all))), 4),
        mean_bias_ugm3=round(float(np.mean(r_all)), 4),
        std_resid_ugm3=round(float(np.std(r_all)), 4),
        p95_abs_resid_ugm3=round(float(np.percentile(np.abs(r_all), 95)), 4),
        loss_history=inv.loss_history,
    )
