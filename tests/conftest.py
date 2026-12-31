"""Shared test fixtures and deterministic multi-station hourly DataFrame builder."""

import pandas as pd


def build_multi_station_fixture(hours: int = 160) -> pd.DataFrame:
    """Create a deterministic multi-station hourly DataFrame for fault/feature invariant tests."""
    ts_grid = pd.date_range("2026-02-01T00:00:00Z", periods=hours, freq="1h", tz="UTC").astype(
        "datetime64[ns, UTC]"
    )
    stations = [
        (1, 1001, "Ref Alpha", "REFERENCE", 21.0285, 105.8542),
        (2, 1002, "Ref Beta", "REFERENCE", 21.0310, 105.8560),
        (3, 1003, "LowCost Faulty", "LOW_COST", 21.0295, 105.8550),
        (4, 1004, "LowCost Drifting", "LOW_COST", 21.0300, 105.8555),
    ]
    rows: list[dict] = []
    for sid, lid, name, stype, lat, lon in stations:
        for h_idx, ts in enumerate(ts_grid):
            if 140 <= h_idx <= 143:
                base_val = {140: 185.0, 141: 230.0, 142: 245.0, 143: 195.0}[h_idx]
            else:
                base_val = 30.0 + float((h_idx + sid) % 6) * 2.0

            pm_val: float | None = base_val
            if sid == 3:
                if h_idx == 10:
                    pm_val = float("nan")
                elif h_idx == 11:
                    pm_val = -3.0
                elif 20 <= h_idx <= 25:
                    pm_val = 45.0
                elif h_idx == 50:
                    pm_val = 420.0
            elif sid == 4:
                pm_val = base_val * 2.2 + 15.0

            rows.append(
                {
                    "timestamp_utc": ts,
                    "sensor_id": sid,
                    "location_id": lid,
                    "station_name": name,
                    "station_type": stype,
                    "lat": lat,
                    "lon": lon,
                    "cohort": "test_cohort",
                    "pm25_raw": pm_val,
                    "is_pm25_out_of_range": pm_val is not None
                    and not pd.isna(pm_val)
                    and (pm_val < 0.0 or pm_val > 1000.0),
                    "temperature_2m": 20.0 + float(h_idx % 5),
                    "relative_humidity_2m": 88.0 if h_idx % 2 == 0 else 72.0,
                    "dew_point_2m": 17.5 + float(h_idx % 4),
                    "surface_pressure": 1012.0,
                    "precipitation": 0.0,
                    "wind_speed_10m": 2.5,
                    "wind_direction_10m": 90.0,
                    "cams_pm2_5": 35.0 if h_idx < 140 or h_idx > 143 else 170.0,
                    "cams_pm10": 50.0 if h_idx < 140 or h_idx > 143 else 230.0,
                    "cams_dust": 4.0,
                    "cams_aerosol_optical_depth": 0.6,
                }
            )
    return pd.DataFrame(rows)
