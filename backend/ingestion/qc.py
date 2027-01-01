"""Automated 4-rule Air Quality QC pipeline (RFC-2026-01 Section 6.3)."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd


@dataclass(frozen=True)
class CoverageGateResult:
    """Result of the 4th QC rule (Coverage Gate & circular wind variance)."""

    passed: bool
    avg_active_stations: float
    min_active_stations: int
    wind_circular_variance: float
    n_hours: int
    reason: str


def apply_observation_qc(
    obs_df: pd.DataFrame,
    stations_df: pd.DataFrame,
    flatline_hours: int = 6,
    flatline_std_eps: float = 1e-3,
    spike_upper_ugm3: float = 600.0,
    buddy_iqr_mult: float = 4.0,
    buddy_abs_ugm3: float = 150.0,
) -> pd.DataFrame:
    """Apply Rules 1-3 of the RFC-2026-01 Automated QC Pipeline.

    Expected columns in ``obs_df``: ``ts_utc``, ``station_id``, ``pm25_raw``.
    Expected columns in ``stations_df``: ``station_id``, ``utm_x``, ``utm_y``.
    Returns a copy with ``pm25_clean`` and ``qc_flag`` in
    ``{'OK', 'NEG', 'SPIKE', 'FLATLINE', 'OUTLIER', 'MISSING'}``.
    """
    df = obs_df.copy()
    df["ts_utc"] = pd.to_datetime(df["ts_utc"], utc=True)
    df = df.sort_values(["station_id", "ts_utc"]).reset_index(drop=True)

    flags = np.full(len(df), "OK", dtype=object)
    raw = pd.to_numeric(df["pm25_raw"], errors="coerce").to_numpy(dtype=np.float64)

    # Rule 1: Range Check (MISSING / NEG / SPIKE)
    missing_mask = ~np.isfinite(raw)
    neg_mask = (~missing_mask) & (raw < 0.0)
    spike_mask = (~missing_mask) & (raw > spike_upper_ugm3)
    flags[missing_mask] = "MISSING"
    flags[neg_mask] = "NEG"
    flags[spike_mask] = "SPIKE"

    # Rule 2: Flat-line Detection (std < 1e-3 for >= flatline_hours consecutive hours)
    for _, grp in df.groupby("station_id", sort=False):
        idx = grp.index.to_numpy()
        vals = raw[idx]
        n = len(vals)
        if n < flatline_hours:
            continue
        valid = np.isfinite(vals)
        flat_local = np.zeros(n, dtype=bool)
        for start in range(n - flatline_hours + 1):
            window_valid = valid[start : start + flatline_hours]
            if not np.all(window_valid):
                continue
            window_vals = vals[start : start + flatline_hours]
            if float(np.std(window_vals)) < flatline_std_eps:
                flat_local[start : start + flatline_hours] = True
        flat_indices = idx[flat_local]
        for fi in flat_indices:
            if flags[fi] == "OK":
                flags[fi] = "FLATLINE"

    # Rule 3: Spatial Buddy Check against median of 3 nearest stations in same hour
    coord_map = (
        stations_df.drop_duplicates("station_id")
        .set_index("station_id")[["utm_x", "utm_y"]]
        .to_dict(orient="index")
    )
    station_ids = list(coord_map.keys())
    nearest_map: dict[str, list[str]] = {}
    for sid in station_ids:
        sx, sy = float(coord_map[sid]["utm_x"]), float(coord_map[sid]["utm_y"])
        dists = []
        for other in station_ids:
            if other == sid:
                continue
            ox, oy = float(coord_map[other]["utm_x"]), float(coord_map[other]["utm_y"])
            dists.append(((sx - ox) ** 2 + (sy - oy) ** 2, other))
        dists.sort(key=lambda x: x[0])
        nearest_map[sid] = [o for _, o in dists[:3]]

    df["qc_flag"] = flags
    for _, grp in df.groupby("ts_utc", sort=False):
        ok_grp = grp[grp["qc_flag"] == "OK"]
        if len(ok_grp) < 3:
            continue
        val_by_station = dict(
            zip(ok_grp["station_id"].astype(str), ok_grp["pm25_raw"].astype(float), strict=False)
        )
        for row_idx, row in ok_grp.iterrows():
            sid = str(row["station_id"])
            val = float(row["pm25_raw"])
            neighbors = [val_by_station[n] for n in nearest_map.get(sid, []) if n in val_by_station]
            if len(neighbors) < 2:
                continue
            med = float(np.median(neighbors))
            q75, q25 = np.percentile(neighbors, [75, 25])
            iqr = max(float(q75 - q25), 1.0)
            diff = abs(val - med)
            if diff > buddy_iqr_mult * iqr and diff > buddy_abs_ugm3:
                flags[int(row_idx)] = "OUTLIER"

    df["qc_flag"] = flags
    df["pm25_clean"] = np.where(df["qc_flag"] == "OK", raw, np.nan)
    return df


def circular_wind_variance(wind_u: np.ndarray, wind_v: np.ndarray) -> float:
    """Compute circular variance V = 1 - R_bar in [0, 1] of hourly wind directions."""
    u = np.asarray(wind_u, dtype=np.float64)
    v = np.asarray(wind_v, dtype=np.float64)
    mag = np.hypot(u, v)
    valid = mag > 1e-6
    if not np.any(valid):
        return 0.0
    cos_mean = float(np.mean(u[valid] / mag[valid]))
    sin_mean = float(np.mean(v[valid] / mag[valid]))
    r_bar = float(np.hypot(cos_mean, sin_mean))
    return float(np.clip(1.0 - r_bar, 0.0, 1.0))


def evaluate_coverage_gate(
    obs_qc_df: pd.DataFrame,
    meteo_df: pd.DataFrame,
    min_stations: int = 6,
    min_circular_variance: float = 0.05,
) -> CoverageGateResult:
    """Evaluate Rule 4 (Coverage Gate): active stations >= M_min & wind direction diversity."""
    ok_counts = (
        obs_qc_df[obs_qc_df["qc_flag"] == "OK"]
        .groupby("ts_utc")["station_id"]
        .nunique()
        .reindex(meteo_df["ts_utc"], fill_value=0)
    )
    avg_active = float(ok_counts.mean()) if len(ok_counts) else 0.0
    min_active = int(ok_counts.min()) if len(ok_counts) else 0
    cvar = circular_wind_variance(
        meteo_df["wind_u_ms"].to_numpy(dtype=np.float64),
        meteo_df["wind_v_ms"].to_numpy(dtype=np.float64),
    )
    passed = (min_active >= min_stations) and (cvar >= min_circular_variance)
    reasons = []
    if min_active < min_stations:
        reasons.append(f"min_active_stations={min_active} < {min_stations}")
    if cvar < min_circular_variance:
        reasons.append(f"wind_circular_variance={cvar:.3f} < {min_circular_variance}")
    return CoverageGateResult(
        passed=passed,
        avg_active_stations=avg_active,
        min_active_stations=min_active,
        wind_circular_variance=cvar,
        n_hours=len(meteo_df),
        reason="OK" if passed else "; ".join(reasons),
    )
