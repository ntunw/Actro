"""Strict Pydantic v2 request/response contracts for Hanoi Inverse PDE API."""

from __future__ import annotations

import math
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field


def _ensure_finite(value: float) -> float:
    if not math.isfinite(value):
        raise ValueError(f"Non-finite floating point value is prohibited: {value}")
    return float(value)


FiniteFloat = Annotated[float, AfterValidator(_ensure_finite)]
DataSourceLiteral = Literal["real", "cached_real", "synthetic_twin"]


class StrictModel(BaseModel):
    """Base schema rejecting NaN/Inf and extra unexpected fields."""

    model_config = ConfigDict(extra="forbid")


class BBoxSchema(StrictModel):
    lat_min: FiniteFloat
    lat_max: FiniteFloat
    lon_min: FiniteFloat
    lon_max: FiniteFloat


class GridMetaSchema(StrictModel):
    nx: int
    ny: int
    n_cells: int
    dx_m: FiniteFloat
    dy_m: FiniteFloat
    utm_epsg: int
    bbox: BBoxSchema


class HealthResponse(StrictModel):
    status: Literal["ok"]
    service: str
    version: str
    model_version: str
    data_source: DataSourceLiteral
    data_source_label_vi: str
    cache_ready: bool
    n_hours: int
    n_stations: int
    last_updated_utc: str
    grid: GridMetaSchema


class StationReadingSchema(StrictModel):
    station_id: str
    name: str
    district: str
    lat: FiniteFloat
    lon: FiniteFloat
    pm25_ugm3: FiniteFloat
    modeled_pm25_ugm3: FiniteFloat
    qc_flag: str


class WindVectorSchema(StrictModel):
    lat: FiniteFloat
    lon: FiniteFloat
    u_ms: FiniteFloat
    v_ms: FiniteFloat
    speed_ms: FiniteFloat
    direction_deg: FiniteFloat


class FieldStatsSchema(StrictModel):
    min: FiniteFloat
    mean: FiniteFloat
    p90: FiniteFloat
    max: FiniteFloat


class HourlyStateResponse(StrictModel):
    hour_index: int
    n_hours: int
    ts_utc: str
    ts_local_ict: str
    data_source: DataSourceLiteral
    wind_u_ms: FiniteFloat
    wind_v_ms: FiniteFloat
    wind_speed_ms: FiniteFloat
    wind_direction_deg: FiniteFloat
    wind_compass_vi: str
    pblh_m: FiniteFloat
    precip_mm: FiniteFloat
    c_bg_ugm3: FiniteFloat
    pm25_stats: FieldStatsSchema
    pm25_grid: list[FiniteFloat]
    wind_vectors: list[WindVectorSchema]
    stations: list[StationReadingSchema]


class HotspotClusterSchema(StrictModel):
    rank: int
    cell_index: int
    grid_i: int
    grid_j: int
    lat: FiniteFloat
    lon: FiniteFloat
    district: str
    corridor_label: str
    flux_ug_m2_s: FiniteFloat
    share_of_total_pct: FiniteFloat


class LossStepSchema(StrictModel):
    iter: FiniteFloat
    total_loss: FiniteFloat
    data_loss: FiniteFloat
    l1_loss: FiniteFloat
    smooth_loss: FiniteFloat
    grad_norm: FiniteFloat


class InversionResponse(StrictModel):
    status: Literal["converged", "max_iter"]
    data_source: DataSourceLiteral
    n_hours: int
    window_start_utc: str
    window_end_utc: str
    solve_time_ms: FiniteFloat
    n_iter: int
    rmse_fit_ugm3: FiniteFloat
    mae_fit_ugm3: FiniteFloat
    active_stations_avg: FiniteFloat
    local_share_pct: FiniteFloat
    background_share_pct: FiniteFloat
    max_flux_ug_m2_s: FiniteFloat
    emission_grid: list[FiniteFloat]
    uncertainty_grid: list[FiniteFloat]
    cell_polygons: list[list[list[FiniteFloat]]]
    cell_centers: list[list[FiniteFloat]]
    hotspots: list[HotspotClusterSchema]
    loss_history: list[LossStepSchema]


class SensorOptimizeRequest(StrictModel):
    k: int = Field(default=5, ge=1, le=15, description="Số cảm biến mới tối ưu cần đề xuất (1..15)")
    exclude_water: bool = Field(default=True, description="Loại bỏ mặt nước sông Hồng và hồ Tây")


class SensorRecommendationSchema(StrictModel):
    rank: int
    cell_index: int
    grid_i: int
    grid_j: int
    lat: FiniteFloat
    lon: FiniteFloat
    district: str
    marginal_fisher_gain: FiniteFloat
    cumulative_logdet_gain: FiniteFloat
    cumulative_uncertainty_reduction_pct: FiniteFloat


class FisherGainPointSchema(StrictModel):
    k: FiniteFloat
    cumulative_logdet_gain: FiniteFloat
    uncertainty_reduction_pct: FiniteFloat
    trace_uncertainty: FiniteFloat


class SensorOptimizeResponse(StrictModel):
    budget_k: int
    exclude_water: bool
    n_existing_stations: int
    n_wind_regimes: int
    n_candidates_evaluated: int
    baseline_trace_uncertainty: FiniteFloat
    final_trace_uncertainty: FiniteFloat
    total_uncertainty_reduction_pct: FiniteFloat
    solve_time_ms: FiniteFloat
    recommendations: list[SensorRecommendationSchema]
    fisher_gain_curve: list[FisherGainPointSchema]
    posterior_uncertainty_grid: list[FiniteFloat]


class SeasonalExposureSchema(StrictModel):
    ne_monsoon_pm25: FiniteFloat
    se_monsoon_pm25: FiniteFloat
    calm_inversion_pm25: FiniteFloat


class AttributionBreakdownSchema(StrictModel):
    local_upwind_pct: FiniteFloat
    regional_background_pct: FiniteFloat


class SiteHourlyPointSchema(StrictModel):
    hour_index: int
    ts_local_ict: str
    pm25_total_ugm3: FiniteFloat
    pm25_local_ugm3: FiniteFloat
    pm25_bg_ugm3: FiniteFloat


class SiteAuditResponse(StrictModel):
    lat: FiniteFloat
    lon: FiniteFloat
    district: str
    grid_cell: list[int]
    in_water_zone: bool
    data_source: DataSourceLiteral
    modeled_pm25_mean_ugm3: FiniteFloat
    modeled_pm25_p90_ugm3: FiniteFloat
    modeled_pm25_current_ugm3: FiniteFloat
    exposure_percentile: FiniteFloat
    risk_level_vi: str
    uncertainty_radius_ugm3: FiniteFloat
    seasonal_exposure: SeasonalExposureSchema
    attribution_breakdown: AttributionBreakdownSchema
    dominant_upwind_direction_deg: FiniteFloat
    dominant_upwind_sector_vi: str
    leeward_safe_sector_vi: str
    nearest_hotspot_name: str
    nearest_hotspot_distance_km: FiniteFloat
    hourly_profile: list[SiteHourlyPointSchema]
    mitigation_recommendations: list[str]


class PlantedSourceSchema(StrictModel):
    name: str
    true_lat: FiniteFloat
    true_lon: FiniteFloat
    recovered_lat: FiniteFloat
    recovered_lon: FiniteFloat
    localization_error_m: FiniteFloat
    localization_error_cells: FiniteFloat


class SyntheticTwinSchema(StrictModel):
    noise_level_pct: FiniteFloat
    n_hours: int
    mean_localization_error_m: FiniteFloat
    max_localization_error_m: FiniteFloat
    mean_localization_error_cells: FiniteFloat
    max_localization_error_cells: FiniteFloat
    spatial_correlation: FiniteFloat
    mass_conservation_error_pct: FiniteFloat
    background_mae_ugm3: FiniteFloat
    solve_time_ms: FiniteFloat
    passed_slo: bool
    sources: list[PlantedSourceSchema]


class LOSOStationMetricSchema(StrictModel):
    station_id: str
    station_name: str
    pde_rmse: FiniteFloat
    idw_rmse: FiniteFloat
    ridge_rmse: FiniteFloat


class LOSOBenchmarkSchema(StrictModel):
    n_stations_evaluated: int
    n_hours: int
    n_wind_shift_hours: int
    pde_rmse: FiniteFloat
    pde_mae: FiniteFloat
    idw_rmse: FiniteFloat
    idw_mae: FiniteFloat
    ridge_rmse: FiniteFloat
    ridge_mae: FiniteFloat
    wind_shift_pde_rmse: FiniteFloat
    wind_shift_idw_rmse: FiniteFloat
    wind_shift_ridge_rmse: FiniteFloat
    rmse_improvement_vs_idw_pct: FiniteFloat
    wind_shift_improvement_vs_idw_pct: FiniteFloat
    per_station: list[LOSOStationMetricSchema]


class ResidualDiagnosticsSchema(StrictModel):
    converged: bool
    n_iter: int
    solve_time_ms: FiniteFloat
    rmse_ugm3: FiniteFloat
    mae_ugm3: FiniteFloat
    mean_bias_ugm3: FiniteFloat
    std_resid_ugm3: FiniteFloat
    p95_abs_resid_ugm3: FiniteFloat
    loss_history: list[LossStepSchema]


class ValidationBenchmarkResponse(StrictModel):
    data_source: DataSourceLiteral
    adjoint_gradient_max_rel_error: FiniteFloat
    twin_test: SyntheticTwinSchema
    loso_benchmark: LOSOBenchmarkSchema
    residual_diagnostics: ResidualDiagnosticsSchema
