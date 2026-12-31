"""Configuration, Pydantic schema, ingestion, Haversine, and HTTP backoff tests."""

from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, cast

import pandas as pd
import pytest
import requests as req
import yaml
from pydantic import ValidationError

from src import load_config
from src.calibration import ConformalQuantileCalibrator
from src.decision_engine import compute_adaptive_duty_cycle, rank_optimal_station_locations
from src.fault_diagnosis import SensorFaultEngine
from src.features import build_physical_features, validate_no_future_leakage
from src.ingest import (
    _extract_utc_timestamp,
    _parse_rate_limit_wait,
    _request_with_backoff,
    assemble_silver_dataframe,
    audit_hanoi_openaq_stations,
    haversine_km,
    summarize_station_overlap,
)
from src.schemas import (
    SensorStatus,
    SilverHourlyRecord,
    StationMeta,
    validate_silver_dataframe,
)


def test_config_yaml_loads_required_keys() -> None:
    """Verify config.yaml loads cleanly and contains all required domain keys."""
    config = load_config(Path("config.yaml"))

    assert config["project"]["target_parameter"] == "pm25"
    assert config["project"]["name"] == "Air Sensor Control System"

    region = config["region"]
    assert region["center_lat"] == pytest.approx(21.0285)
    assert region["center_lon"] == pytest.approx(105.8542)
    assert region["radius_meters"] == 25000
    assert region["timezone"] == "Asia/Bangkok"

    apis = config["apis"]
    assert apis["openaq_base_url"] == "https://api.openaq.org/v3"
    assert apis["open_meteo_archive_url"] == "https://archive-api.open-meteo.com/v1/archive"
    assert len(apis["open_meteo_hourly_variables"]) == 7

    qc = config["quality_control"]
    assert qc["high_humidity_threshold"] == pytest.approx(85.0)
    assert qc["min_valid_pm25"] == pytest.approx(0.0)
    assert qc["max_valid_pm25"] == pytest.approx(1000.0)
    assert "max_interpolate_hours" not in qc


def test_sensor_status_enum_members() -> None:
    """Verify SensorStatus contains the exact 5 diagnostic states."""
    expected = {
        "HEALTHY",
        "SUSPECT_DRIFT",
        "FAULT_FLATLINE",
        "FAULT_SPIKE",
        "OFFLINE",
    }
    assert {status.value for status in SensorStatus} == expected


def test_station_meta_validation_success() -> None:
    """Verify StationMeta accepts valid metadata and strips surrounding whitespace."""
    ref_station = StationMeta(
        location_id=2178,
        sensor_id=3917,
        name="  Hanoi Reference Monitor  ",
        station_type="REFERENCE",
        is_mobile=False,
        lat=21.0285,
        lon=105.8542,
        first_utc=datetime(2023, 1, 1, tzinfo=UTC),
        last_utc=datetime(2024, 1, 1, tzinfo=UTC),
    )
    assert ref_station.station_type == "REFERENCE"
    assert ref_station.name == "Hanoi Reference Monitor"
    assert ref_station.first_utc is not None

    low_cost_station = StationMeta(
        location_id=9991,
        sensor_id=10001,
        name="Hanoi Low-Cost Node",
        station_type="LOW_COST",
        is_mobile=False,
        lat=21.03,
        lon=105.85,
    )
    assert low_cost_station.station_type == "LOW_COST"
    assert low_cost_station.first_utc is None
    assert low_cost_station.last_utc is None


def test_extract_utc_timestamp_returns_datetime() -> None:
    """Verify OpenAQ UTC strings are parsed into timezone-aware datetimes."""
    timestamp = _extract_utc_timestamp({"utc": "2023-01-01T00:00:00Z"})

    assert timestamp == datetime(2023, 1, 1, tzinfo=UTC)


@pytest.mark.parametrize(
    "invalid_payload",
    [
        {
            "location_id": "invalid_int",
            "sensor_id": 100,
            "name": "Bad ID Station",
            "station_type": "REFERENCE",
            "is_mobile": False,
            "lat": 21.0285,
            "lon": 105.8542,
        },
        {
            "location_id": 100,
            "sensor_id": 200,
            "name": "Bad Type Station",
            "station_type": "UNKNOWN_TYPE",
            "is_mobile": False,
            "lat": 21.0285,
            "lon": 105.8542,
        },
        {
            "location_id": 100,
            "sensor_id": 200,
            "name": "Bad Coordinate Station",
            "station_type": "LOW_COST",
            "is_mobile": False,
            "lat": "not_a_float",
            "lon": 105.8542,
        },
        {
            "location_id": 100,
            "sensor_id": 200,
            "name": "Out of Bounds Latitude",
            "station_type": "LOW_COST",
            "is_mobile": False,
            "lat": 95.0,
            "lon": 105.8542,
        },
        {
            "location_id": 100,
            "sensor_id": 200,
            "name": "   ",
            "station_type": "LOW_COST",
            "is_mobile": False,
            "lat": 21.0285,
            "lon": 105.8542,
        },
    ],
)
def test_station_meta_validation_errors(invalid_payload: dict) -> None:
    """Verify StationMeta raises ValidationError on invalid types or domain values."""
    with pytest.raises(ValidationError):
        StationMeta(**invalid_payload)


def test_audit_hanoi_openaq_stations_requires_api_key(monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify audit_hanoi_openaq_stations raises ValueError when OPENAQ_API_KEY is missing."""
    monkeypatch.delenv("OPENAQ_API_KEY", raising=False)
    with pytest.raises(ValueError, match="OPENAQ_API_KEY"):
        audit_hanoi_openaq_stations(config_path="config.yaml")

    monkeypatch.setenv("OPENAQ_API_KEY", "   ")
    with pytest.raises(ValueError, match="OPENAQ_API_KEY"):
        audit_hanoi_openaq_stations(config_path="config.yaml")


def test_skeleton_modules_importable() -> None:
    """Verify core modules expose expected classes and functions."""
    assert callable(build_physical_features)
    assert callable(validate_no_future_leakage)
    assert callable(rank_optimal_station_locations)
    assert callable(compute_adaptive_duty_cycle)
    assert SensorFaultEngine("config.yaml") is not None
    assert ConformalQuantileCalibrator("config.yaml") is not None


def test_haversine_and_summarize_station_overlap(tmp_path: Path) -> None:
    """Verify Haversine distance calculation and overlap summary on static station metadata."""
    assert haversine_km(21.0285, 105.8542, 21.0285, 105.8542) == pytest.approx(0.0, abs=1e-9)

    lat_step_km = haversine_km(21.0, 105.8, 22.0, 105.8)
    assert 111.0 < lat_step_km < 111.4

    cfg = load_config("config.yaml")
    overlap_csv_path = tmp_path / "hanoi_overlap_audit.csv"
    cfg["paths"]["overlap_audit_csv"] = str(overlap_csv_path)
    temp_cfg_path = tmp_path / "config.yaml"
    temp_cfg_path.write_text(yaml.safe_dump(cfg), encoding="utf-8")

    static_stations = pd.DataFrame(
        [
            {
                "location_id": 1,
                "sensor_id": 101,
                "name": "Ref Near",
                "station_type": "REFERENCE",
                "is_mobile": False,
                "lat": 21.0285,
                "lon": 105.8542,
                "first_utc": "2026-01-01T00:00:00Z",
                "last_utc": "2026-01-20T00:00:00Z",
            },
            {
                "location_id": 2,
                "sensor_id": 102,
                "name": "Ref Far",
                "station_type": "REFERENCE",
                "is_mobile": False,
                "lat": 21.1500,
                "lon": 105.9500,
                "first_utc": "2026-01-01T00:00:00Z",
                "last_utc": "2026-02-01T00:00:00Z",
            },
            {
                "location_id": 3,
                "sensor_id": 103,
                "name": "LowCost Stationary",
                "station_type": "LOW_COST",
                "is_mobile": False,
                "lat": 21.0385,
                "lon": 105.8542,
                "first_utc": "2026-01-10T00:00:00Z",
                "last_utc": "2026-01-25T00:00:00Z",
            },
            {
                "location_id": 4,
                "sensor_id": 104,
                "name": "LowCost Mobile Excluded",
                "station_type": "LOW_COST",
                "is_mobile": True,
                "lat": 21.0285,
                "lon": 105.8542,
                "first_utc": "2026-01-01T00:00:00Z",
                "last_utc": "2026-01-30T00:00:00Z",
            },
        ]
    )

    overlap_df = summarize_station_overlap(static_stations, config_path=temp_cfg_path)

    assert overlap_csv_path.is_file()
    assert len(overlap_df) == 1
    row = overlap_df.iloc[0]
    assert row["location_id"] == 3
    assert row["nearest_ref_id"] == 1
    assert row["nearest_ref_name"] == "Ref Near"
    assert row["nearest_ref_km"] == pytest.approx(
        haversine_km(21.0385, 105.8542, 21.0285, 105.8542),
        abs=1e-3,
    )
    assert row["overlap_days"] == pytest.approx(10.0)


def test_silver_utc_timezone_contract() -> None:
    """Verify Silver contract enforces timezone-aware UTC timestamps and strips station_name."""
    naive_dt = datetime(2026, 2, 1, 12, 0)
    bangkok_tz = timezone(timedelta(hours=7))
    non_utc_dt = datetime(2026, 2, 1, 12, 0, tzinfo=bangkok_tz)
    utc_dt = datetime(2026, 2, 1, 12, 0, tzinfo=UTC)

    base_kwargs: dict[str, Any] = {
        "sensor_id": 14581375,
        "location_id": 6123215,
        "station_name": " Dragon ",
        "station_type": "LOW_COST",
        "lat": 20.9933,
        "lon": 105.9441,
        "cohort": "cohort_active_2025_2026",
        "pm25_raw": 42.0,
        "is_pm25_out_of_range": False,
    }

    with pytest.raises(ValidationError):
        SilverHourlyRecord(timestamp_utc=naive_dt, **base_kwargs)

    with pytest.raises(ValidationError):
        SilverHourlyRecord(timestamp_utc=non_utc_dt, **base_kwargs)

    valid_rec = SilverHourlyRecord(timestamp_utc=utc_dt, **base_kwargs)
    assert valid_rec.timestamp_utc.tzinfo == UTC
    assert valid_rec.station_name == "Dragon"


def test_assemble_silver_deduplicates_and_flags_out_of_range() -> None:
    """Verify assemble_silver_dataframe keeps UTC ns dtype, deduplicates keys, strips names, and flags bounds."""
    cfg = load_config("config.yaml")
    weather_cols = list(cfg["apis"]["open_meteo_hourly_variables"])
    cams_cols = [f"cams_{c}" for c in cfg["apis"]["open_meteo_cams_variables"]]

    stations_meta = pd.DataFrame(
        [
            {
                "location_id": 6123215,
                "sensor_id": 14581375,
                "name": "Dragon  ",
                "station_type": "LOW_COST",
                "is_mobile": False,
                "lat": 20.9933,
                "lon": 105.9441,
            }
        ]
    )

    timestamps = pd.to_datetime(
        [
            "2026-02-01T00:00:00Z",
            "2026-02-01T00:00:00Z",
            "2026-02-01T01:00:00Z",
            "2026-02-01T02:00:00Z",
            "2026-02-01T03:00:00Z",
        ],
        utc=True,
    )
    sensor_df = pd.DataFrame(
        {
            "timestamp_utc": timestamps,
            "sensor_id": [14581375] * 5,
            "cohort": ["cohort_active_2025_2026"] * 5,
            "pm25_raw": [-5.0, -5.0, 50.0, 1005.0, float("nan")],
            "has_flags": [False] * 5,
            "observed_count": pd.Series([1, 1, 1, 1, 0], dtype="Int64"),
            "percent_complete": [100.0, 100.0, 100.0, 100.0, 0.0],
        }
    )

    unique_ts = pd.to_datetime(
        [
            "2026-02-01T00:00:00Z",
            "2026-02-01T01:00:00Z",
            "2026-02-01T02:00:00Z",
            "2026-02-01T03:00:00Z",
        ],
        utc=True,
    )
    weather_df = pd.DataFrame({"timestamp_utc": unique_ts, **{col: [1.0] * 4 for col in weather_cols}})
    cams_df = pd.DataFrame({"timestamp_utc": unique_ts, **{col: [2.0] * 4 for col in cams_cols}})

    silver_df = assemble_silver_dataframe(
        sensor_frames=[sensor_df],
        stations_meta_df=stations_meta,
        weather_df=weather_df,
        cams_df=cams_df,
        config=cfg,
    )

    assert isinstance(silver_df["timestamp_utc"].dtype, pd.DatetimeTZDtype)
    assert str(silver_df["timestamp_utc"].dtype.tz) == "UTC"
    assert silver_df["timestamp_utc"].dtype.unit == "ns"
    assert len(silver_df) == 4
    assert (silver_df["station_name"] == "Dragon").all()
    assert not silver_df.duplicated(subset=["sensor_id", "timestamp_utc"]).any()
    assert silver_df["is_pm25_out_of_range"].tolist() == [True, False, True, False]

    bad_df = silver_df.copy()
    bad_df["timestamp_utc"] = bad_df["timestamp_utc"].dt.tz_localize(None)
    with pytest.raises(ValueError, match="UTC"):
        validate_silver_dataframe(bad_df, config=cfg)


def test_haversine_antipodal_and_backoff_retry_and_epoch_cap(monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify haversine clamps rounding overflow and HTTP backoff retries network errors with wait cap."""
    dist = haversine_km(0.0, 0.0, 0.0, 180.0)
    assert 20000.0 < dist < 20030.0

    assert _parse_rate_limit_wait("9999999999", fallback_seconds=2.0, max_wait=60.0) == pytest.approx(60.0)

    sleeps: list[float] = []
    monkeypatch.setattr("src.ingest.time.sleep", lambda s: sleeps.append(s))

    class _DummyResp:
        def __init__(self, status_code: int) -> None:
            self.status_code = status_code
            self.headers: dict[str, str] = {}

        def raise_for_status(self) -> None:
            if self.status_code >= 400:
                raise req.HTTPError(f"HTTP {self.status_code}")

    class _DummySession:
        def __init__(self) -> None:
            self.calls = 0

        def get(self, *args, **kwargs):
            self.calls += 1
            if self.calls == 1:
                raise req.exceptions.Timeout("boom")
            return _DummyResp(200)

    sess = _DummySession()
    resp = _request_with_backoff(
        cast(req.Session, sess),
        "https://example.com",
        {},
        None,
        timeout=5,
        max_retries=2,
        backoff_base=1.0,
    )
    assert resp.status_code == 200
    assert sess.calls == 2
    assert len(sleeps) == 1
    assert 1.0 <= sleeps[0] <= 60.0


def test_load_verified_joblib_detects_tampering(tmp_path: Path) -> None:
    """Verify SHA-256 manifest verification passes valid artifacts and rejects tampered files."""
    import joblib

    from src.utils import load_verified_joblib, write_model_checksums

    model_file = tmp_path / "dummy.joblib"
    manifest_file = tmp_path / "checksums.sha256"
    joblib.dump({"ok": 1}, model_file)
    write_model_checksums([model_file], checksums_path=manifest_file)

    assert load_verified_joblib(model_file, checksums_path=manifest_file, require_manifest=True) == {"ok": 1}

    model_file.write_bytes(model_file.read_bytes() + b"x")
    with pytest.raises(ValueError, match="SHA-256 mismatch"):
        load_verified_joblib(model_file, checksums_path=manifest_file, require_manifest=True)

    with pytest.raises(FileNotFoundError, match="manifest"):
        load_verified_joblib(model_file, checksums_path=tmp_path / "missing.sha256", require_manifest=True)
