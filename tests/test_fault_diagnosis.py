"""SensorFaultEngine 5-state classification, causality, and health score tests."""

import pandas as pd
import pytest

from src import load_config
from src.fault_diagnosis import SensorFaultEngine
from src.features import build_physical_features, validate_no_future_leakage
from src.schemas import SensorStatus
from tests.conftest import build_multi_station_fixture


def test_sensor_fault_engine_five_states_and_citywide_episode() -> None:
    """Verify SensorFaultEngine detects all 5 states while preserving citywide pollution surges as HEALTHY."""
    df = build_multi_station_fixture(hours=160)
    engine = SensorFaultEngine("config.yaml")
    diagnosed = engine.diagnose_dataframe(df)

    ts_grid = sorted(df["timestamp_utc"].unique())

    def _status_at(sid: int, hour_idx: int) -> str:
        row = diagnosed[(diagnosed["sensor_id"] == sid) & (diagnosed["timestamp_utc"] == ts_grid[hour_idx])]
        return str(row["sensor_status"].iloc[0])

    assert _status_at(3, 10) == SensorStatus.OFFLINE.value
    assert _status_at(3, 11) == SensorStatus.OFFLINE.value

    assert _status_at(3, 19) == SensorStatus.HEALTHY.value
    for h_idx in range(20, 25):
        assert _status_at(3, h_idx) == SensorStatus.HEALTHY.value
    assert _status_at(3, 25) == SensorStatus.FAULT_FLATLINE.value
    assert _status_at(3, 26) == SensorStatus.HEALTHY.value

    retro = SensorFaultEngine("config.yaml", causal_flatline=False).diagnose_dataframe(df)
    for h_idx in range(20, 26):
        row_r = retro[(retro["sensor_id"] == 3) & (retro["timestamp_utc"] == ts_grid[h_idx])]
        assert str(row_r["sensor_status"].iloc[0]) == SensorStatus.FAULT_FLATLINE.value

    assert _status_at(3, 50) == SensorStatus.FAULT_SPIKE.value
    assert _status_at(4, 130) == SensorStatus.SUSPECT_DRIFT.value

    for sid in (1, 2, 3):
        for h_idx in range(140, 144):
            assert _status_at(sid, h_idx) == SensorStatus.HEALTHY.value

    assert (diagnosed["is_clean_for_training"] == (diagnosed["sensor_status"] == SensorStatus.HEALTHY.value)).all()
    expected_valid_hw = ~diagnosed["sensor_status"].isin(
        [
            SensorStatus.OFFLINE.value,
            SensorStatus.FAULT_FLATLINE.value,
            SensorStatus.FAULT_SPIKE.value,
        ]
    )
    assert (diagnosed["is_valid_hardware"] == expected_valid_hw).all()
    drift_row = diagnosed[(diagnosed["sensor_id"] == 4) & (diagnosed["timestamp_utc"] == ts_grid[130])].iloc[0]
    assert bool(drift_row["is_clean_for_training"]) is False
    assert bool(drift_row["is_valid_hardware"]) is True


def test_perturbation_anti_leakage_end_to_end() -> None:
    """Verify Perturbation Test passes end-to-end including mid-flatline cutoff."""
    raw_df = build_multi_station_fixture(hours=160)
    cfg = load_config("config.yaml")
    engine = SensorFaultEngine(cfg)

    def _pipeline_fn(input_df: pd.DataFrame) -> pd.DataFrame:
        diagnosed = engine.diagnose_dataframe(input_df)
        return build_physical_features(diagnosed, config=cfg, save_parquet=False)

    cutoff = sorted(raw_df["timestamp_utc"].unique())[100]
    assert validate_no_future_leakage(raw_df, _pipeline_fn, cutoff_timestamp=cutoff) is True

    cutoff_mid_flatline = sorted(raw_df["timestamp_utc"].unique())[22]
    assert validate_no_future_leakage(raw_df, _pipeline_fn, cutoff_timestamp=cutoff_mid_flatline) is True


def test_fault_engine_recomputes_stale_out_of_range_flag() -> None:
    """Verify stale is_pm25_out_of_range=False cannot bypass physical range [0, 1000] check."""
    df = build_multi_station_fixture(hours=12)
    single = df[df["sensor_id"] == 1].copy()
    single["is_pm25_out_of_range"] = False
    single.iloc[3, single.columns.get_loc("pm25_raw")] = 5000.0
    single.iloc[4, single.columns.get_loc("pm25_raw")] = -10.0

    diagnosed = SensorFaultEngine("config.yaml").diagnose_dataframe(single)
    assert diagnosed.iloc[3]["sensor_status"] == SensorStatus.OFFLINE.value
    assert bool(diagnosed.iloc[3]["is_pm25_out_of_range"]) is True
    assert diagnosed.iloc[4]["sensor_status"] == SensorStatus.OFFLINE.value
    assert bool(diagnosed.iloc[4]["is_pm25_out_of_range"]) is True


def test_clean_air_small_bias_not_flagged_as_drift() -> None:
    """Verify clean-air days (e.g. 12 vs 17 ug/m3) do not trigger false SUSPECT_DRIFT alarms."""
    hours = 150
    ts_grid = pd.date_range("2026-02-01T00:00:00Z", periods=hours, freq="1h", tz="UTC").astype(
        "datetime64[ns, UTC]"
    )
    rows: list[dict] = []
    for h_idx, ts in enumerate(ts_grid):
        wobble = float(h_idx % 3) * 0.2
        rows.append(
            {
                "timestamp_utc": ts,
                "sensor_id": 1,
                "location_id": 1001,
                "station_name": "Clean Ref",
                "station_type": "REFERENCE",
                "lat": 21.0285,
                "lon": 105.8542,
                "cohort": "clean_test",
                "pm25_raw": 12.0 + wobble,
                "is_pm25_out_of_range": False,
                "cams_pm2_5": 12.0,
            }
        )
        rows.append(
            {
                "timestamp_utc": ts,
                "sensor_id": 2,
                "location_id": 1002,
                "station_name": "Clean Urban Ref",
                "station_type": "REFERENCE",
                "lat": 21.0300,
                "lon": 105.8550,
                "cohort": "clean_test",
                "pm25_raw": 17.0 + wobble,
                "is_pm25_out_of_range": False,
                "cams_pm2_5": 12.0,
            }
        )

    diagnosed = SensorFaultEngine("config.yaml").diagnose_dataframe(pd.DataFrame(rows))
    urban_statuses = diagnosed[diagnosed["sensor_id"] == 2]["sensor_status"]
    assert (urban_statuses == SensorStatus.HEALTHY.value).all()


def test_low_uptime_station_health_score_bounded() -> None:
    """Verify a station with 15% valid uptime (excluding OFFLINE) has health_score <= 20."""
    cfg = load_config("config.yaml")
    cfg["cohorts"] = {
        "uptime_test": {
            "start_date": "2026-02-01",
            "end_date": "2026-02-10",
            "sensor_ids": [1, 2],
        }
    }
    ts_grid = pd.date_range("2026-02-01T00:00:00Z", periods=240, freq="1h", tz="UTC").astype(
        "datetime64[ns, UTC]"
    )
    rows: list[dict] = []
    for h_idx, ts in enumerate(ts_grid):
        rows.append(
            {
                "timestamp_utc": ts,
                "sensor_id": 1,
                "location_id": 1001,
                "station_name": "Healthy Ref",
                "station_type": "REFERENCE",
                "lat": 21.0285,
                "lon": 105.8542,
                "cohort": "uptime_test",
                "pm25_raw": 30.0 + float(h_idx % 5),
                "is_pm25_out_of_range": False,
                "cams_pm2_5": 30.0,
            }
        )
        if h_idx < 36:
            pm_val = 31.0 + float(h_idx % 5)
        elif h_idx < 48:
            pm_val = float("nan")
        else:
            continue
        rows.append(
            {
                "timestamp_utc": ts,
                "sensor_id": 2,
                "location_id": 1002,
                "station_name": "Low Uptime Ref",
                "station_type": "REFERENCE",
                "lat": 21.0295,
                "lon": 105.8550,
                "cohort": "uptime_test",
                "pm25_raw": pm_val,
                "is_pm25_out_of_range": False,
                "cams_pm2_5": 30.0,
            }
        )

    engine = SensorFaultEngine(cfg)
    diagnosed = engine.diagnose_dataframe(pd.DataFrame(rows))
    summary = engine.compute_fault_audit_summary(diagnosed)

    low_row = summary[summary["sensor_id"] == 2].iloc[0]
    assert low_row["valid_rows"] == 36
    assert low_row["offline_count"] == 12
    assert low_row["completeness_pct"] == pytest.approx(15.0)
    assert low_row["health_score"] <= 20.0
