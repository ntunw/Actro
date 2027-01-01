"""Gate 1 verification suite for Hanoi meteorology, AQ ingestion, QC, and Parquet cache."""

from __future__ import annotations

import numpy as np
import pandas as pd

from backend.config import settings
from backend.ingestion.fetch_hanoi import load_hanoi_snapshot
from backend.ingestion.qc import apply_observation_qc, circular_wind_variance, evaluate_coverage_gate
from backend.physics.grid import HanoiGrid
from backend.physics.pde_solver import wind_met_to_uv


def test_wind_conversion_cardinal_directions() -> None:
    """Verify meteorological wind direction (FROM North CW) converts accurately to physics (u, v)."""
    # North wind (0 deg, blowing North -> South): u = 0, v = -W
    u_n, v_n = wind_met_to_uv(4.0, 0.0)
    assert np.isclose(u_n, 0.0, atol=1e-12)
    assert np.isclose(v_n, -4.0, atol=1e-12)

    # East wind (90 deg, blowing East -> West): u = -W, v = 0
    u_e, v_e = wind_met_to_uv(5.0, 90.0)
    assert np.isclose(u_e, -5.0, atol=1e-12)
    assert np.isclose(v_e, 0.0, atol=1e-12)

    # South wind (180 deg, blowing South -> North): u = 0, v = +W
    u_s, v_s = wind_met_to_uv(3.0, 180.0)
    assert np.isclose(u_s, 0.0, atol=1e-12)
    assert np.isclose(v_s, 3.0, atol=1e-12)

    # West wind (270 deg, blowing West -> East): u = +W, v = 0
    u_w, v_w = wind_met_to_uv(2.5, 270.0)
    assert np.isclose(u_w, 2.5, atol=1e-12)
    assert np.isclose(v_w, 0.0, atol=1e-12)


def test_qc_pipeline_detects_neg_spike_flatline_and_outlier() -> None:
    """Verify all 4 RFC-2026-01 QC rules flag corrupted sensor values cleanly."""
    grid = HanoiGrid()
    stations = pd.DataFrame(
        [
            {"station_id": "s1", "utm_x": grid.x_min + 5000.0, "utm_y": grid.y_min + 5000.0},
            {"station_id": "s2", "utm_x": grid.x_min + 6000.0, "utm_y": grid.y_min + 5000.0},
            {"station_id": "s3", "utm_x": grid.x_min + 5000.0, "utm_y": grid.y_min + 6000.0},
            {"station_id": "s4", "utm_x": grid.x_min + 6000.0, "utm_y": grid.y_min + 6000.0},
        ]
    )
    hours = pd.date_range("2026-12-01", periods=8, freq="h", tz="UTC")
    rows = []
    for t_i, ts in enumerate(hours):
        # s1: flatline for 6 hours [0..5], negative at 6, spike at 7
        s1_val = 42.0 if t_i < 6 else (-5.0 if t_i == 6 else 750.0)
        # s2: spatial outlier at hour 2 (+220 above neighbors)
        s2_val = 260.0 if t_i == 2 else 35.0 + t_i
        rows.extend(
            [
                {"ts_utc": ts, "station_id": "s1", "pm25_raw": s1_val},
                {"ts_utc": ts, "station_id": "s2", "pm25_raw": s2_val},
                {"ts_utc": ts, "station_id": "s3", "pm25_raw": 34.0 + t_i},
                {"ts_utc": ts, "station_id": "s4", "pm25_raw": 36.0 + t_i},
            ]
        )
    qc_df = apply_observation_qc(pd.DataFrame(rows), stations)

    s1_flags = qc_df[qc_df["station_id"] == "s1"]["qc_flag"].tolist()
    assert all(f == "FLATLINE" for f in s1_flags[:6])
    assert s1_flags[6] == "NEG"
    assert s1_flags[7] == "SPIKE"

    s2_h2_flag = qc_df[(qc_df["station_id"] == "s2") & (qc_df["ts_utc"] == hours[2])]["qc_flag"].iloc[0]
    assert s2_h2_flag == "OUTLIER"


def test_hanoi_snapshot_integrity() -> None:
    """Gate 1: Verify persisted data/hanoi_snapshot.parquet has valid meteorology, coords, and PBLH."""
    assert settings.snapshot_path.exists(), "Run `python3 -m backend.ingestion.fetch_hanoi` first"
    assert settings.snapshot_path.stat().st_size < 5 * 1024 * 1024  # < 5 MB offline bundle SLO

    stations_df, meteo_df, obs_df, data_source = load_hanoi_snapshot()
    assert data_source in {"real", "cached_real", "synthetic_twin"}
    assert len(meteo_df) >= 168, "Expected at least 7 days (168h) of hourly meteorology"
    assert len(stations_df) >= 8, "Expected >= 8 Hanoi monitoring stations"
    assert len(obs_df) == len(meteo_df) * len(stations_df)

    # No NaN or Inf values in meteorology
    for col in ["wind_speed_ms", "wind_direction_deg", "wind_u_ms", "wind_v_ms", "pblh_m", "precip_mm", "weight_wt"]:
        vals = meteo_df[col].to_numpy(dtype=np.float64)
        assert np.all(np.isfinite(vals)), f"Non-finite values found in {col}"

    # PBLH strictly within [150, 2500] m
    assert float(meteo_df["pblh_m"].min()) >= settings.pblh_min_m
    assert float(meteo_df["pblh_m"].max()) <= settings.pblh_max_m

    # Wind vectors non-degenerate and consistent with speed
    recomputed_speed = np.hypot(meteo_df["wind_u_ms"], meteo_df["wind_v_ms"])
    assert np.allclose(recomputed_speed, meteo_df["wind_speed_ms"], atol=1e-9)
    assert circular_wind_variance(meteo_df["wind_u_ms"].to_numpy(), meteo_df["wind_v_ms"].to_numpy()) > 0.05

    # Valid WGS84 Hanoi coordinates
    assert stations_df["lat"].between(settings.lat_min, settings.lat_max).all()
    assert stations_df["lon"].between(settings.lon_min, settings.lon_max).all()

    # Valid PM2.5 readings & coverage gate pass
    ok_obs = obs_df[obs_df["qc_flag"] == "OK"]
    assert len(ok_obs) > 0
    assert np.all(np.isfinite(ok_obs["pm25_clean"].to_numpy(dtype=np.float64)))
    assert float(ok_obs["pm25_clean"].min()) >= 0.0

    gate = evaluate_coverage_gate(obs_df, meteo_df, min_stations=6, min_circular_variance=0.05)
    assert gate.passed, f"Coverage gate failed: {gate.reason}"
