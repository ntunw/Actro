"""Cached offline artifact/model loaders and shared UI labels for Actro views."""

import json
from pathlib import Path
from typing import Any, Literal

import pandas as pd
import streamlit as st

from src import load_config
from src.calibration import check_retrain_required
from src.decision_engine import rank_optimal_station_locations
from src.stress_engine import explain_single_hour_shap
from src.utils import load_verified_joblib

NAV_SCREENS = [
    "Tổng quan",
    "Hiệu chuẩn AI",
    "Chẩn đoán Lỗi",
    "Quy hoạch & ROI",
    "Stress Lab",
]

STATION_TYPE_VI = {
    "REFERENCE": "Chuẩn (Ref)",
    "LOW_COST": "Giá rẻ (Low-Cost)",
}

STATION_TYPE_COMPACT_VI = {
    "REFERENCE": "Chuẩn",
    "LOW_COST": "Giá rẻ",
}


@st.cache_resource(show_spinner=False)
def load_cached_models(config_path: str = "config.yaml") -> dict[str, Any]:
    """Load SHA-256 verified Track A and Track B CQR models into memory once."""
    cfg = load_config(config_path)
    paths_cfg = cfg["paths"]
    return {
        "track_a": load_verified_joblib(paths_cfg["track_a_model_joblib"]),
        "track_b": load_verified_joblib(paths_cfg["track_b_model_joblib"]),
    }


@st.cache_data(show_spinner=False)
def load_cached_artifacts(config_path: str = "config.yaml") -> dict[str, Any]:
    """Load pre-computed Gold/Silver Parquet, CSV, and JSON artifacts offline."""
    cfg = load_config(config_path)
    paths_cfg = cfg["paths"]

    gold_df = pd.read_parquet(paths_cfg["features_gold_parquet"])
    gold_df["timestamp_utc"] = pd.to_datetime(gold_df["timestamp_utc"], utc=True)

    preds_a = pd.read_parquet(paths_cfg["track_a_predictions_parquet"])
    preds_a["timestamp_utc"] = pd.to_datetime(preds_a["timestamp_utc"], utc=True)

    preds_b = pd.read_parquet(paths_cfg["track_b_predictions_parquet"])
    preds_b["timestamp_utc"] = pd.to_datetime(preds_b["timestamp_utc"], utc=True)

    fault_summary = pd.read_csv(paths_cfg["fault_audit_summary_csv"])
    fault_summary["station_name"] = fault_summary["station_name"].astype(str).str.strip()

    stations_audit = pd.read_parquet(paths_cfg["stations_audit_parquet"])
    stations_audit["name"] = stations_audit["name"].astype(str).str.strip()

    benchmark_report = json.loads(
        Path(paths_cfg["calibration_benchmark_report_json"]).read_text(encoding="utf-8")
    )
    placement_plan = json.loads(
        Path(paths_cfg["station_placement_plan_json"]).read_text(encoding="utf-8")
    )
    duty_sim = json.loads(
        Path(paths_cfg["duty_cycle_simulation_json"]).read_text(encoding="utf-8")
    )

    return {
        "config": cfg,
        "gold_df": gold_df,
        "preds_a": preds_a,
        "preds_b": preds_b,
        "fault_summary": fault_summary,
        "stations_audit": stations_audit,
        "benchmark_report": benchmark_report,
        "placement_plan": placement_plan,
        "duty_sim": duty_sim,
    }


@st.cache_data(show_spinner=False)
def cached_rank_placement(
    mode_key: Literal["revival", "expansion"],
    w_u: float,
    w_p: float,
    config_path: str = "config.yaml",
) -> pd.DataFrame:
    """Cache greedy station placement rankings; return precomputed JSON at default weights."""
    artifacts = load_cached_artifacts(config_path)
    cfg = artifacts["config"]
    default_wu = float(cfg["decision_engine"]["placement"]["uncertainty_weight"])
    default_wp = float(cfg["decision_engine"]["placement"]["population_weight"])

    if abs(w_u - default_wu) < 1e-6 and abs(w_p - default_wp) < 1e-6:
        plan_key = "expansion_plan_top5" if mode_key == "expansion" else "revival_plan_top5"
        return pd.DataFrame(artifacts["placement_plan"][plan_key])

    models = load_cached_models(config_path)
    ranked_df = rank_optimal_station_locations(
        stations_df=artifacts["stations_audit"],
        candidate_grid_df=None,
        config_path=cfg,
        gold_df=artifacts["gold_df"],
        track_b_model=models["track_b"],
        uncertainty_weight=w_u,
        population_weight=w_p,
        mode=mode_key,
    )
    if not isinstance(ranked_df, pd.DataFrame):
        raise TypeError(f"Expected DataFrame from rank_optimal_station_locations for mode={mode_key!r}.")
    return ranked_df


@st.cache_data(show_spinner=False)
def cached_single_hour_shap(selected_ts_iso: str, config_path: str = "config.yaml") -> dict[str, Any]:
    """Cache single-hour Track A TreeSHAP explanation keyed by ISO timestamp."""
    artifacts = load_cached_artifacts(config_path)
    models = load_cached_models(config_path)
    cfg = artifacts["config"]
    gold_df = artifacts["gold_df"]
    target_sid = int(cfg["calibration"]["target_sensor_id"])
    target_cohort = str(cfg["calibration"]["target_cohort"])
    target_ts = pd.Timestamp(selected_ts_iso)
    target_ts = target_ts.tz_localize("UTC") if target_ts.tzinfo is None else target_ts.tz_convert("UTC")
    row_gold = gold_df.loc[
        (gold_df["sensor_id"] == target_sid)
        & (gold_df["cohort"] == target_cohort)
        & (gold_df["timestamp_utc"] == target_ts)
    ].iloc[[0]]
    return explain_single_hour_shap(models["track_a"], row_gold)


@st.cache_data(show_spinner=False)
def cached_retrain_status(config_path: str = "config.yaml") -> dict[str, Any]:
    """Cache holdout retrain monitoring status for the global Top Bar."""
    artifacts = load_cached_artifacts(config_path)
    report_mon = artifacts["benchmark_report"].get("track_a", {}).get("retrain_monitor_holdout")
    if isinstance(report_mon, dict) and "retrain_required" in report_mon:
        return report_mon
    cfg = artifacts["config"]
    preds_a = artifacts["preds_a"]
    mon_cfg = cfg["calibration"]["retrain_monitor"]
    holdout_preds = preds_a.loc[preds_a["split_type"] == "holdout"].sort_values("timestamp_utc")
    return check_retrain_required(
        y_true=holdout_preds["y_true"],
        q10=holdout_preds["q10"],
        q90=holdout_preds["q90"],
        timestamps=holdout_preds["timestamp_utc"],
        window_days=int(mon_cfg["window_days"]),
        min_coverage=float(mon_cfg["min_coverage"]),
        max_coverage=float(mon_cfg["max_coverage"]),
    )
