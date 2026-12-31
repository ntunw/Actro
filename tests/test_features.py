"""Feature engineering, anti-leakage, fault masking, and timestamp resilience tests."""

import pandas as pd

from src import load_config
from src.decision_engine import compute_adaptive_duty_cycle
from src.fault_diagnosis import SensorFaultEngine
from src.features import build_physical_features, validate_no_future_leakage
from src.schemas import SensorStatus
from tests.conftest import build_multi_station_fixture


def test_hourly_grid_lag_integrity_with_10h_gap() -> None:
    """Verify a 10-hour missing gap makes pm25_lag_1h NaN immediately after the gap."""
    df = build_multi_station_fixture(hours=30)
    ts_grid = sorted(df["timestamp_utc"].unique())
    gap_timestamps = set(ts_grid[10:20])
    gapped_df = df[~((df["sensor_id"] == 3) & (df["timestamp_utc"].isin(gap_timestamps)))].copy()

    cfg = load_config("config.yaml")
    diagnosed = SensorFaultEngine(cfg).diagnose_dataframe(gapped_df)
    gold = build_physical_features(diagnosed, config=cfg, save_parquet=False)

    post_gap_row = gold[(gold["sensor_id"] == 3) & (gold["timestamp_utc"] == ts_grid[20])].iloc[0]
    assert pd.isna(post_gap_row["pm25_lag_1h"])
    assert pd.isna(post_gap_row["pm25_lag_3h"])
    assert pd.isna(post_gap_row["pm25_lag_6h"])


def test_leave_self_out_spatial_integrity() -> None:
    """Verify mutating sensor A's pm25_raw never alters sensor A's own ref_idw_pm25."""
    df_base = build_multi_station_fixture(hours=30)
    df_base["sensor_status"] = SensorStatus.HEALTHY.value

    df_mutated = df_base.copy()
    mask_ref_a = df_mutated["sensor_id"] == 1
    df_mutated.loc[mask_ref_a, "pm25_raw"] = df_mutated.loc[mask_ref_a, "pm25_raw"] + 250.0

    cfg = load_config("config.yaml")
    gold_base = build_physical_features(df_base, config=cfg, save_parquet=False)
    gold_mutated = build_physical_features(df_mutated, config=cfg, save_parquet=False)

    ref_a_base = gold_base[gold_base["sensor_id"] == 1].sort_values("timestamp_utc").reset_index(drop=True)
    ref_a_mut = gold_mutated[gold_mutated["sensor_id"] == 1].sort_values("timestamp_utc").reset_index(drop=True)

    pd.testing.assert_series_equal(ref_a_base["ref_idw_pm25"], ref_a_mut["ref_idw_pm25"], check_exact=True)
    pd.testing.assert_series_equal(ref_a_base["ref_nearest_pm25"], ref_a_mut["ref_nearest_pm25"], check_exact=True)
    pd.testing.assert_series_equal(
        ref_a_base["active_ref_neighbors_count"],
        ref_a_mut["active_ref_neighbors_count"],
        check_exact=True,
    )


def test_perturbation_anti_leakage_build_physical_features() -> None:
    """Verify build_physical_features itself passes Perturbation Anti-Leakage at any cutoff."""
    raw_df = build_multi_station_fixture(hours=60)
    cfg = load_config("config.yaml")
    diagnosed = SensorFaultEngine(cfg).diagnose_dataframe(raw_df)

    cutoff = sorted(diagnosed["timestamp_utc"].unique())[22]
    assert (
        validate_no_future_leakage(
            diagnosed,
            lambda d: build_physical_features(d, config=cfg, save_parquet=False),
            cutoff_timestamp=cutoff,
        )
        is True
    )


def test_features_mask_hard_faults_before_lag_and_rolling() -> None:
    """Verify OFFLINE/FAULT_SPIKE/FAULT_FLATLINE do not contaminate subsequent lag/rolling features."""
    cfg = load_config("config.yaml")
    df = build_multi_station_fixture(hours=160)
    diagnosed = SensorFaultEngine(cfg).diagnose_dataframe(df)
    gold = build_physical_features(diagnosed, config=cfg, save_parquet=False)
    ts_grid = sorted(gold["timestamp_utc"].unique())

    after_spike = gold[(gold["sensor_id"] == 3) & (gold["timestamp_utc"] == ts_grid[51])].iloc[0]
    assert pd.isna(after_spike["pm25_lag_1h"])
    assert after_spike["pm25_roll_mean_6h"] < 100.0

    # SUSPECT_DRIFT stays unmasked so Track A learns drift calibration
    after_drift = gold[(gold["sensor_id"] == 4) & (gold["timestamp_utc"] == ts_grid[131])].iloc[0]
    assert pd.notna(after_drift["pm25_lag_1h"])


def test_duplicate_and_non_hourly_timestamps_resilience() -> None:
    """Verify fault engine, feature builder, and duty cycling handle duplicate and :15 timestamps cleanly."""
    cfg = load_config("config.yaml")
    df = build_multi_station_fixture(hours=15)
    sub = df[df["sensor_id"] == 1].copy()
    sub.iloc[2, sub.columns.get_loc("timestamp_utc")] = sub.iloc[2]["timestamp_utc"] + pd.Timedelta(minutes=15)
    dup = pd.concat([sub, sub.iloc[[0]]], ignore_index=True)

    diag = SensorFaultEngine(cfg).diagnose_dataframe(dup)
    assert len(diag) == len(dup)

    gold = build_physical_features(diag, config=cfg, save_parquet=False)
    assert len(gold) == len(dup)
    assert pd.notna(gold.iloc[2]["pm25_lag_1h"])

    duty = compute_adaptive_duty_cycle(gold, config=cfg, sensor_id=1)
    assert duty["dragon_summary"]["total_valid_hours"] == len(dup)
