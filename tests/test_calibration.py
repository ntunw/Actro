"""Conformalized LightGBM calibration, anti-leakage whitelist, LOSO-CV, and monitor tests."""

import pandas as pd
import pytest

from src import load_config
from src.calibration import (
    ConformalQuantileCalibrator,
    check_retrain_required,
    temporal_three_way_split,
    temporal_two_way_split,
    validate_track_a_features,
    validate_track_b_features,
)
from src.features import build_physical_features
from src.schemas import SensorStatus
from tests.conftest import build_multi_station_fixture


@pytest.mark.parametrize(
    "forbidden_col",
    ["ref_idw_pm25", "ref_nearest_pm25", "ref_nearest_dist_km", "ref_neighbors_std", "active_ref_neighbors_count"],
)
def test_track_a_whitelist_forbids_reference_columns(forbidden_col: str) -> None:
    """Verify Track A whitelist strictly rejects all ref_* and neighbor count columns."""
    cfg = load_config("config.yaml")
    base_feats = list(cfg["calibration"]["track_a_features"])
    validate_track_a_features(base_feats)

    with pytest.raises(ValueError, match="whitelist"):
        validate_track_a_features([*base_feats, forbidden_col])

    cal = ConformalQuantileCalibrator(cfg, track="A")
    df = build_multi_station_fixture(hours=20)
    df[forbidden_col] = 10.0
    with pytest.raises(ValueError, match="whitelist"):
        cal.fit(df, target_col="pm25_raw", feature_cols=["temperature_2m", forbidden_col])


@pytest.mark.parametrize(
    "forbidden_col",
    ["lat", "lon", "pm25_raw", "pm25_lag_1h", "pm25_roll_mean_6h", "pm25_x_rh", "pm25_x_hygro", "pm25_minus_cams"],
)
def test_track_b_whitelist_forbids_target_pm25_columns(forbidden_col: str) -> None:
    """Verify Track B whitelist strictly rejects raw lat/lon and target-station PM2.5 columns."""
    cfg = load_config("config.yaml")
    base_feats = list(cfg["calibration"]["track_b_features"])
    assert "lat" not in base_feats
    assert "lon" not in base_feats
    validate_track_b_features(base_feats)

    with pytest.raises(ValueError, match="whitelist"):
        validate_track_b_features([*base_feats, forbidden_col])

    cal = ConformalQuantileCalibrator(cfg, track="B")
    df = build_multi_station_fixture(hours=20)
    df[forbidden_col] = 10.0
    with pytest.raises(ValueError, match="whitelist"):
        cal.fit(df, target_col="pm25_raw", feature_cols=["dist_to_center_km", "ref_idw_pm25", forbidden_col])


def test_temporal_split_strict_ordering() -> None:
    """Verify temporal splits strictly satisfy train_max < cal_min and cal_max < test_min."""
    df = build_multi_station_fixture(hours=50)
    tr, cal, te = temporal_three_way_split(df, train_ratio=0.60, cal_ratio=0.20, time_col="timestamp_utc")
    assert tr["timestamp_utc"].max() < cal["timestamp_utc"].min()
    assert cal["timestamp_utc"].max() < te["timestamp_utc"].min()

    fit_df, cal_df = temporal_two_way_split(df, train_ratio=0.80, time_col="timestamp_utc")
    assert fit_df["timestamp_utc"].max() < cal_df["timestamp_utc"].min()


def test_loso_cv_disjoint_stations_and_monotonicity(monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify LOSO-CV never leaks held-out sensor_id into train/cal and enforces 0 <= q10 <= q50 <= q90."""
    cfg = load_config("config.yaml")
    cfg["calibration"]["track_b_lgbm_params"]["n_estimators"] = 10
    cfg["calibration"]["track_b_lgbm_params"]["min_child_samples"] = 2

    raw_df = build_multi_station_fixture(hours=30)
    raw_df["sensor_status"] = SensorStatus.HEALTHY.value
    gold_df = build_physical_features(raw_df, config=cfg, save_parquet=False)
    ref_df = gold_df[gold_df["station_type"] == "REFERENCE"].copy()

    observed_splits: list[tuple[set[int], set[int]]] = []
    orig_fit = ConformalQuantileCalibrator.fit

    def _spy_fit(self, df, target_col, feature_cols, cal_df=None):
        train_sids = set(df["sensor_id"].astype(int).unique())
        if cal_df is not None:
            train_sids |= set(cal_df["sensor_id"].astype(int).unique())
        observed_splits.append((train_sids, set(ref_df["sensor_id"].astype(int).unique())))
        return orig_fit(self, df, target_col, feature_cols, cal_df=cal_df)

    monkeypatch.setattr(ConformalQuantileCalibrator, "fit", _spy_fit)

    feat_cols = [
        "dist_to_center_km",
        "ref_idw_pm25",
        "cams_pm2_5",
        "cams_minus_idw",
        "ref_nearest_minus_idw",
        "temperature_2m",
        "relative_humidity_2m",
    ]
    calibrator = ConformalQuantileCalibrator(cfg, track="B")
    metrics, preds_df = calibrator.evaluate_loso_cv(
        ref_df,
        target_col="pm25_raw",
        feature_cols=feat_cols,
        station_col="sensor_id",
    )

    assert len(observed_splits) == ref_df["sensor_id"].nunique()
    for train_sids, all_sids in observed_splits:
        assert len(all_sids - train_sids) == 1

    assert len(preds_df) == len(ref_df)
    assert metrics["coverage_pct"] is not None
    assert (preds_df["q10"] >= 0.0).all()
    assert (preds_df["q10"] <= preds_df["q50"]).all()
    assert (preds_df["q50"] <= preds_df["q90"]).all()

    prod_b = ConformalQuantileCalibrator(cfg, track="B").fit(
        ref_df,
        target_col="pm25_raw",
        feature_cols=feat_cols,
    )
    grid_input = ref_df.loc[
        :,
        ["lat", "lon", "ref_idw_pm25", "ref_nearest_pm25", "cams_pm2_5", "temperature_2m", "relative_humidity_2m"],
    ].head(5).copy()
    grid_preds = prod_b.predict_intervals(grid_input)
    assert len(grid_preds) == 5
    assert (grid_preds["q10"] >= 0.0).all()
    assert (grid_preds["q10"] <= grid_preds["q50"]).all()
    assert (grid_preds["q50"] <= grid_preds["q90"]).all()


def test_predict_intervals_physical_monotonicity_edge_cases() -> None:
    """Verify predict_intervals clamps negatives and prevents quantile crossing even under extreme q_hat."""
    cfg = load_config("config.yaml")
    cfg["calibration"]["lgbm_params"]["n_estimators"] = 10
    cfg["calibration"]["lgbm_params"]["min_child_samples"] = 2

    df = build_multi_station_fixture(hours=40)
    single = df[df["sensor_id"] == 1].copy()

    calibrator = ConformalQuantileCalibrator(cfg, track="A")
    calibrator.fit(
        single,
        target_col="pm25_raw",
        feature_cols=["temperature_2m", "relative_humidity_2m", "cams_pm2_5"],
    )
    calibrator.q_hat = -500.0
    preds = calibrator.predict_intervals(single)
    assert (preds["q10"] >= 0.0).all()
    assert (preds["q10"] <= preds["q50"]).all()
    assert (preds["q50"] <= preds["q90"]).all()
    assert (preds["interval_width"] >= 0.0).all()


def test_check_retrain_required_flags_out_of_band_coverage() -> None:
    """Verify check_retrain_required flags RETRAIN_REQUIRED when coverage < 0.65 or > 0.95."""
    ts = pd.date_range("2026-02-01T00:00:00Z", periods=20 * 24, freq="1h", tz="UTC")
    n = len(ts)
    q10 = [20.0] * n
    q90 = [40.0] * n

    y_ok = [30.0 if (i % 5) != 0 else 60.0 for i in range(n)]
    res_ok = check_retrain_required(y_ok, q10, q90, ts, window_days=14)
    assert res_ok["status"] == "OK"
    assert res_ok["retrain_required"] is False

    y_low = [30.0 if (i % 5) < 2 else 60.0 for i in range(n)]
    res_low = check_retrain_required(y_low, q10, q90, ts, window_days=14)
    assert res_low["status"] == "RETRAIN_REQUIRED"
    assert res_low["retrain_required"] is True

    y_high = [30.0] * n
    res_high = check_retrain_required(y_high, q10, q90, ts, window_days=14)
    assert res_high["status"] == "RETRAIN_REQUIRED"
    assert res_high["retrain_required"] is True


def test_calibration_edge_case_validations_and_retrain_min_samples() -> None:
    """Verify calibration guards against empty inputs, NaN targets, bad quantiles, and startup noise."""
    cfg = load_config("config.yaml")
    bad_cfg = load_config("config.yaml")
    bad_cfg["calibration"]["quantiles"] = [0.5, 0.9]
    with pytest.raises(ValueError, match="quantiles"):
        ConformalQuantileCalibrator(bad_cfg, track="A")

    df = build_multi_station_fixture(hours=20)
    single = df[df["sensor_id"] == 1].copy()
    cal = ConformalQuantileCalibrator(cfg, track="A")
    with pytest.raises(ValueError, match="non-empty"):
        cal.fit(single.iloc[:0], target_col="pm25_raw", feature_cols=["temperature_2m"])

    nan_df = single.copy()
    nan_df.iloc[0, nan_df.columns.get_loc("pm25_raw")] = float("nan")
    with pytest.raises(ValueError, match="NaN"):
        cal.fit(nan_df, target_col="pm25_raw", feature_cols=["temperature_2m"])

    with pytest.raises(ValueError, match="non-empty"):
        cal.measure_inference_latency_ms(single.iloc[:0])

    res_small = check_retrain_required(
        [100.0] * 5,
        [10.0] * 5,
        [20.0] * 5,
        pd.date_range("2026-02-01", periods=5, freq="1h", tz="UTC"),
        min_samples=24,
    )
    assert res_small["status"] == "INSUFFICIENT_DATA"
    assert res_small["retrain_required"] is False
