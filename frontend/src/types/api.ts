export type DataSourceFlag = "real" | "cached_real" | "synthetic_twin";

export type ViewMode = "inversion" | "pm25" | "sensors" | "validation";

export interface GridBBox {
  lat_min: number;
  lat_max: number;
  lon_min: number;
  lon_max: number;
}

export interface GridMeta {
  nx: number;
  ny: number;
  n_cells: number;
  dx_m: number;
  dy_m: number;
  utm_epsg: number;
  bbox: GridBBox;
}

export interface HealthResponse {
  status: "ok";
  service: string;
  version: string;
  model_version: string;
  data_source: DataSourceFlag;
  data_source_label_vi: string;
  cache_ready: boolean;
  n_hours: number;
  n_stations: number;
  last_updated_utc: string;
  grid: GridMeta;
}

export interface StationReading {
  station_id: string;
  name: string;
  district: string;
  lat: number;
  lon: number;
  pm25_ugm3: number;
  modeled_pm25_ugm3: number;
  qc_flag: string;
}

export interface WindVector {
  lat: number;
  lon: number;
  u_ms: number;
  v_ms: number;
  speed_ms: number;
  direction_deg: number;
}

export interface FieldStats {
  min: number;
  mean: number;
  p90: number;
  max: number;
}

export interface HourlyStateResponse {
  hour_index: number;
  n_hours: number;
  ts_utc: string;
  ts_local_ict: string;
  data_source: DataSourceFlag;
  wind_u_ms: number;
  wind_v_ms: number;
  wind_speed_ms: number;
  wind_direction_deg: number;
  wind_compass_vi: string;
  pblh_m: number;
  precip_mm: number;
  c_bg_ugm3: number;
  pm25_stats: FieldStats;
  pm25_grid: number[];
  wind_vectors: WindVector[];
  stations: StationReading[];
}

export interface HotspotCluster {
  rank: number;
  cell_index: number;
  grid_i: number;
  grid_j: number;
  lat: number;
  lon: number;
  district: string;
  corridor_label: string;
  flux_ug_m2_s: number;
  share_of_total_pct: number;
}

export interface LossStep {
  iter: number;
  total_loss: number;
  data_loss: number;
  l1_loss: number;
  smooth_loss: number;
  grad_norm: number;
}

export interface InversionResponse {
  status: "converged" | "max_iter";
  data_source: DataSourceFlag;
  n_hours: number;
  window_start_utc: string;
  window_end_utc: string;
  solve_time_ms: number;
  n_iter: number;
  rmse_fit_ugm3: number;
  mae_fit_ugm3: number;
  active_stations_avg: number;
  local_share_pct: number;
  background_share_pct: number;
  max_flux_ug_m2_s: number;
  emission_grid: number[];
  uncertainty_grid: number[];
  cell_polygons: [number, number][][];
  cell_centers: [number, number][];
  hotspots: HotspotCluster[];
  loss_history: LossStep[];
}

export interface SensorRecommendation {
  rank: number;
  cell_index: number;
  grid_i: number;
  grid_j: number;
  lat: number;
  lon: number;
  district: string;
  marginal_fisher_gain: number;
  cumulative_logdet_gain: number;
  cumulative_uncertainty_reduction_pct: number;
}

export interface FisherGainPoint {
  k: number;
  cumulative_logdet_gain: number;
  uncertainty_reduction_pct: number;
  trace_uncertainty: number;
}

export interface SensorOptimizeResponse {
  budget_k: number;
  exclude_water: boolean;
  n_existing_stations: number;
  n_wind_regimes: number;
  n_candidates_evaluated: number;
  baseline_trace_uncertainty: number;
  final_trace_uncertainty: number;
  total_uncertainty_reduction_pct: number;
  solve_time_ms: number;
  recommendations: SensorRecommendation[];
  fisher_gain_curve: FisherGainPoint[];
  posterior_uncertainty_grid: number[];
}

export interface SiteHourlyPoint {
  hour_index: number;
  ts_local_ict: string;
  pm25_total_ugm3: number;
  pm25_local_ugm3: number;
  pm25_bg_ugm3: number;
}

export interface SiteAuditResponse {
  lat: number;
  lon: number;
  district: string;
  grid_cell: [number, number];
  in_water_zone: boolean;
  data_source: DataSourceFlag;
  modeled_pm25_mean_ugm3: number;
  modeled_pm25_p90_ugm3: number;
  modeled_pm25_current_ugm3: number;
  exposure_percentile: number;
  risk_level_vi: string;
  uncertainty_radius_ugm3: number;
  seasonal_exposure: {
    ne_monsoon_pm25: number;
    se_monsoon_pm25: number;
    calm_inversion_pm25: number;
  };
  attribution_breakdown: {
    local_upwind_pct: number;
    regional_background_pct: number;
  };
  dominant_upwind_direction_deg: number;
  dominant_upwind_sector_vi: string;
  leeward_safe_sector_vi: string;
  nearest_hotspot_name: string;
  nearest_hotspot_distance_km: number;
  hourly_profile: SiteHourlyPoint[];
  mitigation_recommendations: string[];
}

export interface PlantedSourceResult {
  name: string;
  true_lat: number;
  true_lon: number;
  recovered_lat: number;
  recovered_lon: number;
  localization_error_m: number;
  localization_error_cells: number;
}

export interface ValidationBenchmarkResponse {
  data_source: DataSourceFlag;
  adjoint_gradient_max_rel_error: number;
  twin_test: {
    noise_level_pct: number;
    n_hours: number;
    mean_localization_error_m: number;
    max_localization_error_m: number;
    mean_localization_error_cells: number;
    max_localization_error_cells: number;
    spatial_correlation: number;
    mass_conservation_error_pct: number;
    background_mae_ugm3: number;
    solve_time_ms: number;
    passed_slo: boolean;
    sources: PlantedSourceResult[];
  };
  loso_benchmark: {
    n_stations_evaluated: number;
    n_hours: number;
    n_wind_shift_hours: number;
    pde_rmse: number;
    pde_mae: number;
    idw_rmse: number;
    idw_mae: number;
    ridge_rmse: number;
    ridge_mae: number;
    wind_shift_pde_rmse: number;
    wind_shift_idw_rmse: number;
    wind_shift_ridge_rmse: number;
    rmse_improvement_vs_idw_pct: number;
    wind_shift_improvement_vs_idw_pct: number;
    per_station: {
      station_id: string;
      station_name: string;
      pde_rmse: number;
      idw_rmse: number;
      ridge_rmse: number;
    }[];
  };
  residual_diagnostics: {
    converged: boolean;
    n_iter: number;
    solve_time_ms: number;
    rmse_ugm3: number;
    mae_ugm3: number;
    mean_bias_ugm3: number;
    std_resid_ugm3: number;
    p95_abs_resid_ugm3: number;
    loss_history: LossStep[];
  };
}
