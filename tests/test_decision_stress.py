"""Decision engine (placement, duty-cycling, ROI) and Stress Lab engine tests."""

import pandas as pd
import pytest

from src import load_config
from src.calibration import ConformalQuantileCalibrator
from src.decision_engine import (
    compute_adaptive_duty_cycle,
    compute_network_roi,
    rank_optimal_station_locations,
)
from src.features import build_physical_features
from src.schemas import SensorStatus
from src.stress_engine import (
    evaluate_track_a_window,
    explain_single_hour_shap,
    inject_controlled_fault,
    run_scale_latency_benchmark,
    simulate_degraded_api_mode,
    simulate_station_blackout,
)
from src.utils import haversine_km, load_verified_joblib
from tests.conftest import build_multi_station_fixture


def test_greedy_placement_respects_min_spacing() -> None:
    """Verify Greedy Iterative Placement enforces >= min_spacing_km between all pairs in Top 5."""
    cfg = load_config("config.yaml")
    cfg["calibration"]["track_b_lgbm_params"]["n_estimators"] = 10
    cfg["calibration"]["track_b_lgbm_params"]["min_child_samples"] = 2

    raw_df = build_multi_station_fixture(hours=40)
    raw_df["sensor_status"] = SensorStatus.HEALTHY.value
    gold_df = build_physical_features(raw_df, config=cfg, save_parquet=False)

    ref_df = gold_df[gold_df["station_type"] == "REFERENCE"].copy()
    feat_cols = [
        "dist_to_center_km",
        "ref_idw_pm25",
        "cams_pm2_5",
        "cams_minus_idw",
        "temperature_2m",
        "relative_humidity_2m",
    ]
    model_b = ConformalQuantileCalibrator(cfg, track="B").fit(
        ref_df,
        target_col="pm25_raw",
        feature_cols=feat_cols,
    )

    candidates = pd.DataFrame(
        [
            {"candidate_id": "c1", "name": "Cluster A", "lat": 21.0500, "lon": 105.8500, "population_density_score": 0.99},
            {"candidate_id": "c2", "name": "Cluster A Duplicate", "lat": 21.0510, "lon": 105.8510, "population_density_score": 0.98},
            {"candidate_id": "c3", "name": "West", "lat": 21.0300, "lon": 105.7600, "population_density_score": 0.85},
            {"candidate_id": "c4", "name": "South", "lat": 20.9500, "lon": 105.8500, "population_density_score": 0.80},
            {"candidate_id": "c5", "name": "East", "lat": 21.0200, "lon": 105.9400, "population_density_score": 0.75},
            {"candidate_id": "c6", "name": "North", "lat": 21.1300, "lon": 105.8400, "population_density_score": 0.70},
        ]
    )
    stations_df = (
        ref_df[["location_id", "sensor_id", "station_name", "station_type", "lat", "lon"]]
        .drop_duplicates("sensor_id")
        .rename(columns={"station_name": "name"})
    )

    ranked = rank_optimal_station_locations(
        stations_df=stations_df,
        candidate_grid_df=candidates,
        config_path=cfg,
        gold_df=gold_df,
        track_b_model=model_b,
        top_k=5,
        active_sensor_ids=[1, 2],
    )

    assert len(ranked) == 5
    min_spacing = float(cfg["decision_engine"]["placement"]["min_spacing_km"])
    assert not {"Cluster A", "Cluster A Duplicate"}.issubset(set(ranked["name"]))
    for i in range(len(ranked)):
        for j in range(i + 1, len(ranked)):
            d = haversine_km(
                float(ranked.iloc[i]["lat"]),
                float(ranked.iloc[i]["lon"]),
                float(ranked.iloc[j]["lat"]),
                float(ranked.iloc[j]["lon"]),
            )
            assert d >= min_spacing


def test_adaptive_duty_cycle_safety_override() -> None:
    """Verify 100% of hours with pm25_raw >= 75.0 retain duty_ratio == 1.0."""
    ts_grid = pd.date_range("2026-02-01T00:00:00Z", periods=24, freq="1h", tz="UTC").astype(
        "datetime64[ns, UTC]"
    )
    rows = [
        {
            "timestamp_utc": ts,
            "sensor_id": 14581375,
            "cohort": "cohort_active_2025_2026",
            "is_valid_hardware": True,
            "pm25_raw": 30.0 if h_idx < 12 else 80.0,
            "temperature_2m": 20.0,
            "dew_point_2m": 19.0,
            "dew_point_depression": 1.0,
            "relative_humidity_2m": 92.0,
        }
        for h_idx, ts in enumerate(ts_grid)
    ]
    res = compute_adaptive_duty_cycle(pd.DataFrame(rows), config="config.yaml", sensor_id=14581375)
    sched = res["schedule_df"]

    high_pm = sched[sched["pm25_raw"] >= 75.0]
    assert len(high_pm) == 12
    assert (high_pm["duty_ratio"] == 1.0).all()
    assert res["dragon_summary"]["high_pm25_full_duty_pct"] == 100.0
    assert res["dragon_summary"]["reduced_duty_hours"] > 0


def test_network_roi_savings_positive_and_consistent() -> None:
    """Verify 3-year ROI calculation yields positive savings, per-node metrics, and realistic scale."""
    roi = compute_network_roi(n_target_nodes=25, n_reference_anchors=5, config="config.yaml")
    assert roi["n_low_cost_nodes"] == 20
    assert roi["all_reference_total_3yr_usd"] > roi["hybrid_total_3yr_usd"]
    assert roi["reference_cost_per_node_3yr_usd"] > roi["hybrid_cost_per_node_3yr_usd"]
    assert roi["savings_usd"] > 0.0
    assert 0.0 < roi["savings_pct"] < 100.0
    assert roi["cost_efficiency_multiplier"] > 1.0
    assert 25 < roi["nodes_deployable_same_budget"] < 500


def test_greedy_placement_fixed_scale_monotonic_scores_and_expansion_active_spacing() -> None:
    """Verify locked iteration-0 uncertainty scale keeps priority_score monotonic and expansion avoids active sites."""
    cfg = load_config("config.yaml")
    plans = rank_optimal_station_locations(config_path=cfg, mode="both")
    assert isinstance(plans, dict)

    min_spacing = float(cfg["decision_engine"]["placement"]["min_spacing_km"])
    for mode_name, df_plan in plans.items():
        scores = df_plan["priority_score"].tolist()
        assert scores == sorted(scores, reverse=True), f"{mode_name} priority_score not monotonic: {scores}"
        for i in range(len(df_plan)):
            for j in range(i + 1, len(df_plan)):
                d = haversine_km(
                    float(df_plan.iloc[i]["lat"]),
                    float(df_plan.iloc[i]["lon"]),
                    float(df_plan.iloc[j]["lat"]),
                    float(df_plan.iloc[j]["lon"]),
                )
                assert d >= min_spacing

    assert (plans["expansion"]["nearest_active_km"] >= min_spacing).all()


def test_nearest_active_km_ignores_virtual_selected_sites() -> None:
    """Verify nearest_active_km measures distance to original active stations, not prior greedy picks."""
    cfg = load_config("config.yaml")
    active_ids = set(cfg["decision_engine"]["placement"]["active_reference_sensor_ids"])
    stations_df = pd.read_parquet(cfg["paths"]["stations_audit_parquet"])
    active_rows = stations_df[stations_df["sensor_id"].isin(active_ids)].drop_duplicates("sensor_id")

    revival = rank_optimal_station_locations(config_path=cfg, mode="revival")
    for _, row in revival.iterrows():
        true_min = min(
            haversine_km(float(row["lat"]), float(row["lon"]), float(r["lat"]), float(r["lon"]))
            for _, r in active_rows.iterrows()
        )
        assert row["nearest_active_km"] == pytest.approx(true_min, abs=1e-2)


def test_inject_controlled_fault_detects_all_three_modes_without_mutating_source() -> None:
    """Verify inject_controlled_fault catches FLATLINE (causal & retro), SPIKE, DRIFT on copy only."""
    raw_df = build_multi_station_fixture(hours=160)
    clean_df = raw_df[raw_df["sensor_id"].isin([1, 2, 3])].copy()
    mask_s3 = clean_df["sensor_id"] == 3
    clean_df.loc[mask_s3, "pm25_raw"] = 32.0 + (clean_df.loc[mask_s3].groupby("sensor_id").cumcount() % 5) * 1.5
    clean_df["is_pm25_out_of_range"] = False
    snapshot = clean_df.copy()

    res_flat = inject_controlled_fault(
        clean_df, fault_type="FLATLINE", start_idx=20, duration_hours=8, magnitude=42.0, target_sensor_id=3
    )
    assert res_flat["detected"] is True
    assert res_flat["status"] == "PASS"
    assert res_flat["detected_hours_count"] == 3
    assert res_flat["first_detected_offset_hours"] == 5
    assert res_flat["simulated_df"]["is_simulated_fault"].sum() == 8

    res_flat_retro = inject_controlled_fault(
        clean_df,
        fault_type="FLATLINE",
        start_idx=20,
        duration_hours=8,
        magnitude=42.0,
        target_sensor_id=3,
        causal_flatline=False,
    )
    assert res_flat_retro["detected_hours_count"] == 8
    assert res_flat_retro["first_detected_offset_hours"] == 0

    res_spike = inject_controlled_fault(
        clean_df, fault_type="SPIKE", start_idx=50, duration_hours=1, magnitude=400.0, target_sensor_id=3
    )
    assert res_spike["detected"] is True
    assert res_spike["status"] == "PASS"

    res_drift = inject_controlled_fault(
        clean_df, fault_type="DRIFT", start_idx=0, duration_hours=135, magnitude=60.0, target_sensor_id=3
    )
    assert res_drift["detected"] is True
    assert res_drift["status"] == "PASS"

    pd.testing.assert_frame_equal(clean_df, snapshot)


def test_spike_injection_high_pm25_stays_within_valid_range() -> None:
    """Verify SPIKE injection on high PM2.5 row caps below max_valid_pm25 so it tests FAULT_SPIKE, not OFFLINE."""
    cfg = load_config("config.yaml")
    df = build_multi_station_fixture(hours=20)
    df.loc[(df["sensor_id"] == 3) & (df.index == df[df["sensor_id"] == 3].index[10]), "pm25_raw"] = 250.0
    res = inject_controlled_fault(
        df, fault_type="SPIKE", start_idx=10, duration_hours=1, magnitude=900.0, config=cfg, target_sensor_id=3
    )
    assert res["status"] == "PASS"
    assert res["detected"] is True


def test_simulate_degraded_api_mode_widens_intervals_without_crashing() -> None:
    """Verify DEGRADED_MODE handles missing weather/CAMS cleanly without crash or synthetic fallback."""
    cfg = load_config("config.yaml")
    cfg["calibration"]["lgbm_params"]["n_estimators"] = 10
    cfg["calibration"]["lgbm_params"]["min_child_samples"] = 2

    df = build_multi_station_fixture(hours=40)
    single = df[df["sensor_id"] == 1].copy()
    feat_cols = ["pm25_raw", "temperature_2m", "relative_humidity_2m", "cams_pm2_5"]

    cal = ConformalQuantileCalibrator(cfg, track="A").fit(
        single, target_col="pm25_raw", feature_cols=feat_cols
    )
    res = simulate_degraded_api_mode(single.tail(3).copy(), cal, missing_mode="weather_outage", config=cfg)

    assert res["status"] == "DEGRADED_MODE"
    assert res["crashed"] is False
    assert res["synthetic_fallback_used"] is False
    assert res["degraded_mean_width"] > res["normal_mean_width"]


def test_explain_single_hour_shap_matches_q50_prediction() -> None:
    """Verify single-hour TreeSHAP contributions + base_value equal raw q50 prediction."""
    cfg = load_config("config.yaml")
    cfg["calibration"]["lgbm_params"]["n_estimators"] = 15
    cfg["calibration"]["lgbm_params"]["min_child_samples"] = 2

    df = build_multi_station_fixture(hours=40)
    single = df[df["sensor_id"] == 1].copy()
    single["dew_point_depression"] = single["temperature_2m"] - single["dew_point_2m"]
    feat_cols = ["temperature_2m", "relative_humidity_2m", "dew_point_depression", "cams_pm2_5"]

    cal = ConformalQuantileCalibrator(cfg, track="A").fit(
        single, target_col="pm25_raw", feature_cols=feat_cols
    )
    res = explain_single_hour_shap(cal, single.tail(1))

    contrib_sum = float(res["contributions_df"]["contribution_ugm3"].sum()) + float(res["base_value"])
    assert contrib_sum == pytest.approx(res["raw_q50_pred"], abs=1e-6)
    assert res["q50"] == pytest.approx(max(0.0, res["raw_q50_pred"]), abs=1e-6)


def test_explain_single_hour_shap_track_b_includes_anchor() -> None:
    """Verify Track B single-hour TreeSHAP includes anchor ref_idw_pm25 and derived feature values."""
    cfg = load_config("config.yaml")
    cfg["calibration"]["track_b_lgbm_params"]["n_estimators"] = 10
    cfg["calibration"]["track_b_lgbm_params"]["min_child_samples"] = 2

    raw_df = build_multi_station_fixture(hours=30)
    raw_df["sensor_status"] = SensorStatus.HEALTHY.value
    gold_df = build_physical_features(raw_df, config=cfg, save_parquet=False)
    ref_df = gold_df[(gold_df["station_type"] == "REFERENCE") & (gold_df["ref_idw_pm25"].notna())].copy()

    feat_cols = ["dist_to_center_km", "ref_idw_pm25", "cams_minus_idw", "temperature_2m"]
    cal_b = ConformalQuantileCalibrator(cfg, track="B").fit(ref_df, target_col="pm25_raw", feature_cols=feat_cols)
    sample = ref_df.tail(1)
    res = explain_single_hour_shap(cal_b, sample)

    expected_anchor = float(sample["ref_idw_pm25"].iloc[0])
    assert res["anchor_value"] == pytest.approx(expected_anchor, abs=1e-6)
    contrib_sum = float(res["contributions_df"]["contribution_ugm3"].sum()) + float(res["base_value"]) + res["anchor_value"]
    assert contrib_sum == pytest.approx(res["raw_q50_pred"], abs=1e-6)
    assert res["q50"] == pytest.approx(max(0.0, res["raw_q50_pred"]), abs=1e-6)
    feat_val_map = dict(zip(res["contributions_df"]["feature"], res["contributions_df"]["feature_value"], strict=True))
    assert feat_val_map["dist_to_center_km"] is not None
    assert feat_val_map["cams_minus_idw"] is not None


def test_evaluate_track_a_window_and_latency_and_blackout_all_four_active() -> None:
    """Verify window slicer, scale latency benchmark, and blackout across all 4 active stations."""
    cfg = load_config("config.yaml")
    preds_a = pd.read_parquet(cfg["paths"]["track_a_predictions_parquet"])
    win = evaluate_track_a_window(preds_a, "2026-02-01T00:00:00Z", "2026-02-15T23:59:59Z")
    assert win["n_samples"] > 0
    assert win["full"]["conformal_lgbm"]["mae"] is not None

    gold_df = pd.read_parquet(cfg["paths"]["features_gold_parquet"])
    model_a = load_verified_joblib(cfg["paths"]["track_a_model_joblib"])
    model_b = load_verified_joblib(cfg["paths"]["track_b_model_joblib"])

    lat = run_scale_latency_benchmark(model_a, model_b, gold_df, n_rows=256)
    assert lat["n_rows"] == 256
    assert lat["track_a_latency_ms"] >= 0.0
    assert lat["track_b_latency_ms"] >= 0.0

    for sid in cfg["decision_engine"]["placement"]["active_reference_sensor_ids"]:
        blk = simulate_station_blackout(gold_df, int(sid), model_b, cfg, days=7)
        assert blk["target_sensor_id"] == int(sid)
        assert blk["remaining_active_count"] == 3
        assert blk["blackout_mean_width_ugm3"] > 0.0
