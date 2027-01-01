"""Precomputed warm-cache engine serving sub-50ms Inverse PDE, Site Audit, and FIM endpoints."""

from __future__ import annotations

import json
import logging
import math
import time
from datetime import UTC, datetime, timedelta
from typing import Any

import numpy as np
import pandas as pd

from backend.api.schemas import (
    AttributionBreakdownSchema,
    BBoxSchema,
    DataSourceLiteral,
    FieldStatsSchema,
    FisherGainPointSchema,
    GridMetaSchema,
    HealthResponse,
    HotspotClusterSchema,
    HourlyStateResponse,
    InversionResponse,
    LOSOBenchmarkSchema,
    LOSOStationMetricSchema,
    LossStepSchema,
    PlantedSourceSchema,
    ResidualDiagnosticsSchema,
    SeasonalExposureSchema,
    SensorOptimizeResponse,
    SensorRecommendationSchema,
    SiteAuditResponse,
    SiteHourlyPointSchema,
    StationReadingSchema,
    SyntheticTwinSchema,
    ValidationBenchmarkResponse,
    WindVectorSchema,
)
from backend.config import DATA_DIR, settings
from backend.ingestion.fetch_hanoi import load_hanoi_snapshot, run_hanoi_ingestion
from backend.ingestion.stations import HANOI_EMISSION_CORRIDORS
from backend.physics.grid import HanoiGrid
from backend.physics.inverse_solver import (
    compute_direct_adjoint_objective_and_grad,
    prepare_hourly_slices,
    solve_inverse_emissions,
)
from backend.physics.pde_solver import build_spatial_gradient_operator
from backend.physics.sensor_optimizer import (
    SensorOptimizationResult,
    optimize_sensor_placement,
)
from backend.physics.validation import (
    _select_high_rotation_window,
    extract_residual_diagnostics,
    run_loso_benchmark,
    run_synthetic_twin_test,
)

logger = logging.getLogger(__name__)

CACHE_VERSION = "v1"
CACHE_META_PATH = DATA_DIR / f"warm_cache_{CACHE_VERSION}.json"
CACHE_ARRAYS_PATH = DATA_DIR / f"warm_cache_{CACHE_VERSION}.npz"
ICT_TZ = UTC

_COMPASS_8_VI: tuple[tuple[str, str], ...] = (
    ("Bắc", "337° – 22°"),
    ("Đông Bắc", "22° – 67°"),
    ("Đông", "67° – 112°"),
    ("Đông Nam", "112° – 157°"),
    ("Nam", "157° – 202°"),
    ("Tây Nam", "202° – 247°"),
    ("Tây", "247° – 292°"),
    ("Tây Bắc", "292° – 337°"),
)


def deg_to_compass_vi(deg: float) -> tuple[str, str]:
    """Convert meteorological azimuth degrees (0=North, CW) to Vietnamese compass sector."""
    norm = float(deg) % 360.0
    idx = int(((norm + 22.5) % 360.0) // 45.0)
    name, rng = _COMPASS_8_VI[idx]
    return name, f"{name} ({rng})"


def _data_source_label_vi(source: DataSourceLiteral) -> str:
    if source == "real":
        return "Open-Meteo & OpenAQ trực tiếp • Inverse PDE"
    if source == "cached_real":
        return "Open-Meteo & OpenAQ lưu đệm • Inverse PDE"
    return "Khí tượng Open-Meteo thực • Bản sao chuẩn Hà Nội (Inverse PDE)"


def _nearest_corridor_label(grid: HanoiGrid, lat: float, lon: float, district: str) -> str:
    """Attach the closest named Hanoi emission corridor if within 3.2 km."""
    x, y = grid.latlon_to_utm(lat, lon)
    best_name = f"Cụm phát thải nội đô — {district}"
    best_d = 3200.0
    for corr in HANOI_EMISSION_CORRIDORS:
        for wlat, wlon in corr.waypoints:
            wx, wy = grid.latlon_to_utm(wlat, wlon)
            dist = math.hypot(x - wx, y - wy)
            if dist < best_d:
                best_d = dist
                best_name = corr.name
    return best_name


def _risk_level_vi(pm25: float) -> str:
    """Vietnamese air quality risk tier aligned with QCVN / WHO PM2.5 thresholds."""
    if pm25 <= 15.0:
        return "Tốt"
    if pm25 <= 35.0:
        return "Trung bình"
    if pm25 <= 55.0:
        return "Nhạy cảm"
    if pm25 <= 90.0:
        return "Xấu"
    return "Rất xấu"


def _compute_adjoint_fd_error(
    grid: HanoiGrid,
    slices: list[Any],
) -> float:
    """Compute real discrete adjoint vs central finite-difference relative error."""
    small = slices[:4]
    l_op = build_spatial_gradient_operator(grid.nx, grid.ny)
    lap = (l_op.T @ l_op).tocsc()
    rng = np.random.default_rng(77)
    x_test = np.concatenate(
        [
            rng.uniform(0.05, 0.35, size=grid.n_cells),
            rng.uniform(18.0, 32.0, size=len(small)),
        ]
    )
    _, grad_adj = compute_direct_adjoint_objective_and_grad(x_test, small, lap, 0.05, 2.0, 3.0)
    eps = 1e-5
    probes = [grid.idx(10, 15), grid.idx(20, 20), grid.idx(30, 25), grid.n_cells, grid.n_cells + 2]
    max_rel = 0.0
    for idx in probes:
        xp = x_test.copy()
        xm = x_test.copy()
        xp[idx] += eps
        xm[idx] -= eps
        fp, _ = compute_direct_adjoint_objective_and_grad(xp, small, lap, 0.05, 2.0, 3.0)
        fm, _ = compute_direct_adjoint_objective_and_grad(xm, small, lap, 0.05, 2.0, 3.0)
        g_fd = (fp - fm) / (2.0 * eps)
        rel = abs(float(grad_adj[idx]) - g_fd) / max(abs(g_fd), 1e-8)
        max_rel = max(max_rel, rel)
    return float(max_rel)


class HanoiEngineService:
    """In-memory warm-cached physics service powering all FastAPI endpoints in < 50ms."""

    def __init__(self) -> None:
        self.grid = HanoiGrid()
        self.ready = False
        self.data_source: DataSourceLiteral = "synthetic_twin"
        self.last_updated_utc: str = ""

        self.stations_df: pd.DataFrame = pd.DataFrame()
        self.meteo_df: pd.DataFrame = pd.DataFrame()
        self.win_meteo_df: pd.DataFrame = pd.DataFrame()
        self.obs_df: pd.DataFrame = pd.DataFrame()

        # Precomputed numpy arrays (72h window)
        self.emission_s: np.ndarray = np.zeros(self.grid.n_cells, dtype=np.float64)
        self.c_bg: np.ndarray = np.zeros(1, dtype=np.float64)
        self.pm25_total_fields: np.ndarray = np.zeros((1, self.grid.n_cells), dtype=np.float64)
        self.pm25_local_fields: np.ndarray = np.zeros((1, self.grid.n_cells), dtype=np.float64)
        self.pm25_bg_fields: np.ndarray = np.zeros((1, self.grid.n_cells), dtype=np.float64)
        self.cell_mean_pm25: np.ndarray = np.zeros(self.grid.n_cells, dtype=np.float64)
        self.uncertainty_std_base: np.ndarray = np.zeros(self.grid.n_cells, dtype=np.float64)
        self.water_mask: np.ndarray = self.grid.water_mask()

        # Static map geometry computed once
        self.cell_polygons: list[list[list[float]]] = [
            self.grid.cell_bounds_wgs84(k) for k in range(self.grid.n_cells)
        ]
        self.cell_centers: list[list[float]] = [
            [round(float(self.grid.cell_lon[k]), 6), round(float(self.grid.cell_lat[k]), 6)]
            for k in range(self.grid.n_cells)
        ]
        self._wind_sample_indices: list[int] = [
            self.grid.idx(i, j) for j in range(2, self.grid.ny - 1, 4) for i in range(2, self.grid.nx - 1, 4)
        ]

        # Precomputed response models & nested FIM cache
        self._hourly_states: list[HourlyStateResponse] = []
        self._inversion_response: InversionResponse | None = None
        self._benchmark_response: ValidationBenchmarkResponse | None = None
        self._fim_cache_land: dict[str, Any] = {}
        self._fim_cache_all: SensorOptimizationResult | None = None

    def initialize(self, force_recompute: bool = False) -> None:
        """Load Hanoi snapshot and populate warm cache (from disk cache or fresh physics run)."""
        t0 = time.perf_counter()
        if not settings.snapshot_path.exists():
            run_hanoi_ingestion(past_days=14, allow_live_openaq=not settings.offline_mode)

        self.stations_df, self.meteo_df, self.obs_df, self.data_source = load_hanoi_snapshot()
        self.win_meteo_df = _select_high_rotation_window(self.meteo_df, window_hours=72)
        self.last_updated_utc = pd.Timestamp(self.win_meteo_df["ts_utc"].max()).strftime(
            "%Y-%m-%dT%H:%M:%SZ"
        )

        snapshot_sig = self._snapshot_signature()
        if not force_recompute and self._try_load_disk_cache(snapshot_sig):
            self.ready = True
            logger.info("Warm cache loaded from disk in %.1f ms", (time.perf_counter() - t0) * 1000.0)
            return

        self._compute_and_persist_cache(snapshot_sig)
        self.ready = True
        logger.info("Warm cache computed and persisted in %.1f ms", (time.perf_counter() - t0) * 1000.0)

    def _snapshot_signature(self) -> str:
        st = settings.snapshot_path.stat()
        return f"{CACHE_VERSION}:{st.st_size}:{int(st.st_mtime)}:{len(self.win_meteo_df)}:{len(self.stations_df)}"

    def _compute_and_persist_cache(self, snapshot_sig: str) -> None:
        """Run exact Phase 2 PDE inversion, hourly reconstructions, FIM K=15, and 3-tier validation."""
        ts_set = set(self.win_meteo_df["ts_utc"].tolist())
        win_obs = self.obs_df[self.obs_df["ts_utc"].isin(ts_set)].copy()

        # 1. Default 72h Hanoi Inversion
        slices = prepare_hourly_slices(
            self.grid, self.stations_df, self.win_meteo_df, win_obs, use_diurnal_profile=True
        )
        inv = solve_inverse_emissions(
            self.grid,
            slices,
            alpha_l1=0.05,
            alpha_smooth=12.0,
            alpha_bg_smooth=15.0,
            max_iter=180,
            record_history=True,
        )
        self.emission_s = inv.emission_s
        self.c_bg = inv.c_bg

        # 2. Decomposed hourly reconstructions (exact linear PDE split: local + regional bg)
        n_hours = len(slices)
        self.pm25_total_fields = np.empty((n_hours, self.grid.n_cells), dtype=np.float64)
        self.pm25_local_fields = np.empty((n_hours, self.grid.n_cells), dtype=np.float64)
        self.pm25_bg_fields = np.empty((n_hours, self.grid.n_cells), dtype=np.float64)

        for t, sl in enumerate(slices):
            c_loc = sl.op.solve_forward(self.emission_s, 0.0)
            c_bg_f = sl.op.solve_forward(np.zeros(self.grid.n_cells, dtype=np.float64), float(self.c_bg[t]))
            self.pm25_local_fields[t] = np.maximum(c_loc, 0.0)
            self.pm25_bg_fields[t] = np.maximum(c_bg_f, 0.0)
            self.pm25_total_fields[t] = self.pm25_local_fields[t] + self.pm25_bg_fields[t]

        self.cell_mean_pm25 = np.mean(self.pm25_total_fields, axis=0)

        # 3. Precompute Fisher D-Optimal placement up to K=15 (exclude_water=True)
        fim15 = optimize_sensor_placement(
            self.grid,
            self.stations_df,
            self.meteo_df,
            budget_k=15,
            exclude_water=True,
        )
        self.uncertainty_std_base = fim15.per_step_std_maps[0]
        self._fim_cache_land = {
            "n_existing_stations": fim15.n_existing_stations,
            "n_wind_regimes": fim15.n_wind_regimes,
            "n_candidates_evaluated": fim15.n_candidates_evaluated,
            "baseline_trace_uncertainty": fim15.baseline_trace_uncertainty,
            "solve_time_ms": fim15.solve_time_ms,
            "recommendations": [
                {
                    "rank": r.rank,
                    "cell_index": r.cell_index,
                    "grid_i": r.grid_i,
                    "grid_j": r.grid_j,
                    "lat": r.lat,
                    "lon": r.lon,
                    "district": r.district,
                    "marginal_fisher_gain": r.marginal_fisher_gain,
                    "cumulative_logdet_gain": r.cumulative_logdet_gain,
                    "cumulative_uncertainty_reduction_pct": r.cumulative_uncertainty_reduction_pct,
                }
                for r in fim15.recommendations
            ],
            "fisher_gain_curve": fim15.fisher_gain_curve,
            "per_step_std_maps": np.stack(fim15.per_step_std_maps, axis=0),
        }

        # 4. 3-Tier Scientific Validation Benchmarks
        adjoint_err = _compute_adjoint_fd_error(self.grid, slices)
        twin = run_synthetic_twin_test(self.grid, self.stations_df, self.meteo_df, noise_level=0.05)
        loso = run_loso_benchmark(
            self.grid, self.stations_df, self.meteo_df, self.obs_df, window_hours=72, max_stations=8
        )
        diag = extract_residual_diagnostics(inv, slices)

        # Build response objects
        hotspots = [
            HotspotClusterSchema(
                rank=h.rank,
                cell_index=h.cell_index,
                grid_i=h.grid_i,
                grid_j=h.grid_j,
                lat=h.lat,
                lon=h.lon,
                district=h.district,
                corridor_label=_nearest_corridor_label(self.grid, h.lat, h.lon, h.district),
                flux_ug_m2_s=h.flux_ug_m2_s,
                share_of_total_pct=h.share_of_total_pct,
            )
            for h in inv.hotspots
        ]
        loss_steps = [LossStepSchema(**step) for step in inv.loss_history]

        self._inversion_response = InversionResponse(
            status="converged" if inv.converged else "max_iter",
            data_source=self.data_source,
            n_hours=inv.n_hours,
            window_start_utc=pd.Timestamp(slices[0].ts_utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            window_end_utc=pd.Timestamp(slices[-1].ts_utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            solve_time_ms=inv.solve_time_ms,
            n_iter=inv.n_iter,
            rmse_fit_ugm3=inv.rmse_fit_ugm3,
            mae_fit_ugm3=inv.mae_fit_ugm3,
            active_stations_avg=inv.active_stations_avg,
            local_share_pct=inv.local_share_pct,
            background_share_pct=inv.background_share_pct,
            max_flux_ug_m2_s=round(float(np.max(self.emission_s)), 4),
            emission_grid=[round(float(v), 4) for v in self.emission_s],
            uncertainty_grid=[round(float(v), 4) for v in self.uncertainty_std_base],
            cell_polygons=self.cell_polygons,
            cell_centers=self.cell_centers,
            hotspots=hotspots,
            loss_history=loss_steps,
        )

        self._benchmark_response = ValidationBenchmarkResponse(
            data_source=self.data_source,
            adjoint_gradient_max_rel_error=float(f"{adjoint_err:.3e}"),
            twin_test=SyntheticTwinSchema(
                noise_level_pct=twin.noise_level_pct,
                n_hours=twin.n_hours,
                mean_localization_error_m=twin.mean_localization_error_m,
                max_localization_error_m=twin.max_localization_error_m,
                mean_localization_error_cells=twin.mean_localization_error_cells,
                max_localization_error_cells=twin.max_localization_error_cells,
                spatial_correlation=twin.spatial_correlation,
                mass_conservation_error_pct=twin.mass_conservation_error_pct,
                background_mae_ugm3=twin.background_mae_ugm3,
                solve_time_ms=twin.solve_time_ms,
                passed_slo=twin.passed_slo,
                sources=[
                    PlantedSourceSchema(
                        name=s.name,
                        true_lat=s.true_lat,
                        true_lon=s.true_lon,
                        recovered_lat=s.recovered_lat,
                        recovered_lon=s.recovered_lon,
                        localization_error_m=s.localization_error_m,
                        localization_error_cells=s.localization_error_cells,
                    )
                    for s in twin.sources
                ],
            ),
            loso_benchmark=LOSOBenchmarkSchema(
                n_stations_evaluated=loso.n_stations_evaluated,
                n_hours=loso.n_hours,
                n_wind_shift_hours=loso.n_wind_shift_hours,
                pde_rmse=loso.pde_rmse,
                pde_mae=loso.pde_mae,
                idw_rmse=loso.idw_rmse,
                idw_mae=loso.idw_mae,
                ridge_rmse=loso.ridge_rmse,
                ridge_mae=loso.ridge_mae,
                wind_shift_pde_rmse=loso.wind_shift_pde_rmse,
                wind_shift_idw_rmse=loso.wind_shift_idw_rmse,
                wind_shift_ridge_rmse=loso.wind_shift_ridge_rmse,
                rmse_improvement_vs_idw_pct=loso.rmse_improvement_vs_idw_pct,
                wind_shift_improvement_vs_idw_pct=loso.wind_shift_improvement_vs_idw_pct,
                per_station=[
                    LOSOStationMetricSchema(
                        station_id=m.station_id,
                        station_name=m.station_name,
                        pde_rmse=m.pde_rmse,
                        idw_rmse=m.idw_rmse,
                        ridge_rmse=m.ridge_rmse,
                    )
                    for m in loso.per_station
                ],
            ),
            residual_diagnostics=ResidualDiagnosticsSchema(
                converged=diag.converged,
                n_iter=diag.n_iter,
                solve_time_ms=diag.solve_time_ms,
                rmse_ugm3=diag.rmse_ugm3,
                mae_ugm3=diag.mae_ugm3,
                mean_bias_ugm3=diag.mean_bias_ugm3,
                std_resid_ugm3=diag.std_resid_ugm3,
                p95_abs_resid_ugm3=diag.p95_abs_resid_ugm3,
                loss_history=loss_steps,
            ),
        )

        self._build_hourly_states()
        self._save_disk_cache(snapshot_sig)

    def _build_hourly_states(self) -> None:
        """Assemble pre-serialized HourlyStateResponse objects for instant <5ms timeline scrubs."""
        n_hours = len(self.win_meteo_df)
        h_all = self.grid.build_observation_matrix(
            self.stations_df["lat"].to_numpy(dtype=np.float64),
            self.stations_df["lon"].to_numpy(dtype=np.float64),
        )
        station_meta = self.stations_df.to_dict(orient="records")

        obs_lookup: dict[tuple[pd.Timestamp, str], tuple[float, str]] = {}
        ts_set = set(self.win_meteo_df["ts_utc"].tolist())
        sub_obs = self.obs_df[self.obs_df["ts_utc"].isin(ts_set)]
        for _, r in sub_obs.iterrows():
            val = float(r["pm25_clean"]) if pd.notna(r["pm25_clean"]) else float(r["pm25_raw"])
            obs_lookup[(pd.Timestamp(r["ts_utc"]), str(r["station_id"]))] = (val, str(r["qc_flag"]))

        states: list[HourlyStateResponse] = []
        for t in range(n_hours):
            mrow = self.win_meteo_df.iloc[t]
            ts = pd.Timestamp(mrow["ts_utc"])
            ts_ict = ts + timedelta(hours=7)
            u = float(mrow["wind_u_ms"])
            v = float(mrow["wind_v_ms"])
            spd = float(mrow["wind_speed_ms"])
            wdir = float(mrow["wind_direction_deg"])
            compass_short, _ = deg_to_compass_vi(wdir)

            c_field = self.pm25_total_fields[t]
            modeled_st = np.asarray(h_all @ c_field, dtype=np.float64)

            st_readings: list[StationReadingSchema] = []
            for idx_s, sm in enumerate(station_meta):
                sid = str(sm["station_id"])
                obs_val, qcf = obs_lookup.get((ts, sid), (float(modeled_st[idx_s]), "MISSING"))
                st_readings.append(
                    StationReadingSchema(
                        station_id=sid,
                        name=str(sm["name"]),
                        district=str(sm["district"]),
                        lat=round(float(sm["lat"]), 6),
                        lon=round(float(sm["lon"]), 6),
                        pm25_ugm3=round(float(obs_val), 2),
                        modeled_pm25_ugm3=round(float(modeled_st[idx_s]), 2),
                        qc_flag=qcf,
                    )
                )

            wind_arrows = [
                WindVectorSchema(
                    lat=round(float(self.grid.cell_lat[k]), 5),
                    lon=round(float(self.grid.cell_lon[k]), 5),
                    u_ms=round(u, 3),
                    v_ms=round(v, 3),
                    speed_ms=round(spd, 2),
                    direction_deg=round(wdir, 1),
                )
                for k in self._wind_sample_indices
            ]

            states.append(
                HourlyStateResponse(
                    hour_index=t,
                    n_hours=n_hours,
                    ts_utc=ts.strftime("%Y-%m-%dT%H:%M:%SZ"),
                    ts_local_ict=ts_ict.strftime("%d/%m %H:%M ICT"),
                    data_source=self.data_source,
                    wind_u_ms=round(u, 3),
                    wind_v_ms=round(v, 3),
                    wind_speed_ms=round(spd, 2),
                    wind_direction_deg=round(wdir, 1),
                    wind_compass_vi=compass_short,
                    pblh_m=round(float(mrow["pblh_m"]), 1),
                    precip_mm=round(float(mrow["precip_mm"]), 2),
                    c_bg_ugm3=round(float(self.c_bg[t]), 2),
                    pm25_stats=FieldStatsSchema(
                        min=round(float(np.min(c_field)), 2),
                        mean=round(float(np.mean(c_field)), 2),
                        p90=round(float(np.percentile(c_field, 90)), 2),
                        max=round(float(np.max(c_field)), 2),
                    ),
                    pm25_grid=[round(float(val), 2) for val in c_field],
                    wind_vectors=wind_arrows,
                    stations=st_readings,
                )
            )
        self._hourly_states = states

    def _save_disk_cache(self, snapshot_sig: str) -> None:
        if self._inversion_response is None or self._benchmark_response is None:
            return
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        np.savez_compressed(
            CACHE_ARRAYS_PATH,
            emission_s=self.emission_s,
            c_bg=self.c_bg,
            pm25_total_fields=self.pm25_total_fields,
            pm25_local_fields=self.pm25_local_fields,
            pm25_bg_fields=self.pm25_bg_fields,
            uncertainty_std_base=self.uncertainty_std_base,
            fim_per_step_std=self._fim_cache_land["per_step_std_maps"],
        )
        inv_meta = self._inversion_response.model_dump()
        # Avoid duplicating heavy arrays inside JSON meta (loaded from compressed npz)
        inv_meta.pop("cell_polygons", None)
        inv_meta.pop("cell_centers", None)
        inv_meta.pop("emission_grid", None)
        inv_meta.pop("uncertainty_grid", None)

        fim_meta = {k: v for k, v in self._fim_cache_land.items() if k != "per_step_std_maps"}
        payload = {
            "signature": snapshot_sig,
            "inversion_meta": inv_meta,
            "benchmark": self._benchmark_response.model_dump(),
            "fim_land": fim_meta,
        }
        CACHE_META_PATH.write_text(json.dumps(payload, allow_nan=False), encoding="utf-8")

    def _try_load_disk_cache(self, snapshot_sig: str) -> bool:
        if not CACHE_META_PATH.exists() or not CACHE_ARRAYS_PATH.exists():
            return False
        try:
            meta = json.loads(CACHE_META_PATH.read_text(encoding="utf-8"))
            if meta.get("signature") != snapshot_sig:
                return False
            arrs = np.load(CACHE_ARRAYS_PATH)
            self.emission_s = np.asarray(arrs["emission_s"], dtype=np.float64)
            self.c_bg = np.asarray(arrs["c_bg"], dtype=np.float64)
            self.pm25_total_fields = np.asarray(arrs["pm25_total_fields"], dtype=np.float64)
            self.pm25_local_fields = np.asarray(arrs["pm25_local_fields"], dtype=np.float64)
            self.pm25_bg_fields = np.asarray(arrs["pm25_bg_fields"], dtype=np.float64)
            self.uncertainty_std_base = np.asarray(arrs["uncertainty_std_base"], dtype=np.float64)
            self.cell_mean_pm25 = np.mean(self.pm25_total_fields, axis=0)

            fim_land = dict(meta["fim_land"])
            fim_land["per_step_std_maps"] = np.asarray(arrs["fim_per_step_std"], dtype=np.float64)
            self._fim_cache_land = fim_land

            inv_meta = dict(meta["inversion_meta"])
            inv_meta["emission_grid"] = [round(float(v), 4) for v in self.emission_s]
            inv_meta["uncertainty_grid"] = [round(float(v), 4) for v in self.uncertainty_std_base]
            inv_meta["cell_polygons"] = self.cell_polygons
            inv_meta["cell_centers"] = self.cell_centers
            self._inversion_response = InversionResponse(**inv_meta)
            self._benchmark_response = ValidationBenchmarkResponse(**meta["benchmark"])
            self._build_hourly_states()
            return True
        except Exception as exc:
            logger.warning("Warm disk cache invalid (%s); recomputing cleanly", exc)
            return False

    def get_health(self) -> HealthResponse:
        return HealthResponse(
            status="ok",
            service=settings.app_name,
            version=settings.app_version,
            model_version="RFC-2026-01-Upwind-Adjoint-v1",
            data_source=self.data_source,
            data_source_label_vi=_data_source_label_vi(self.data_source),
            cache_ready=self.ready,
            n_hours=len(self._hourly_states),
            n_stations=len(self.stations_df),
            last_updated_utc=self.last_updated_utc or datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
            grid=GridMetaSchema(
                nx=self.grid.nx,
                ny=self.grid.ny,
                n_cells=self.grid.n_cells,
                dx_m=round(self.grid.dx, 2),
                dy_m=round(self.grid.dy, 2),
                utm_epsg=self.grid.utm_epsg,
                bbox=BBoxSchema(
                    lat_min=self.grid.lat_min,
                    lat_max=self.grid.lat_max,
                    lon_min=self.grid.lon_min,
                    lon_max=self.grid.lon_max,
                ),
            ),
        )

    def get_state(self, hour_index: int) -> HourlyStateResponse:
        if hour_index < 0 or hour_index >= len(self._hourly_states):
            raise IndexError(
                f"hour_index={hour_index} nằm ngoài phạm vi hợp lệ [0, {len(self._hourly_states) - 1}]"
            )
        return self._hourly_states[hour_index]

    def get_inversion(self) -> InversionResponse:
        if self._inversion_response is None:
            raise RuntimeError("Warm cache not initialized")
        return self._inversion_response

    def get_validation_benchmark(self) -> ValidationBenchmarkResponse:
        if self._benchmark_response is None:
            raise RuntimeError("Warm cache not initialized")
        return self._benchmark_response

    def optimize_sensors(self, k: int, exclude_water: bool = True) -> SensorOptimizeResponse:
        """Return exact Fisher D-Optimal sensor placement for budget K (nested sub-5ms lookup)."""
        t0 = time.perf_counter()
        if exclude_water and self._fim_cache_land:
            recs = [SensorRecommendationSchema(**r) for r in self._fim_cache_land["recommendations"][:k]]
            curve = [FisherGainPointSchema(**pt) for pt in self._fim_cache_land["fisher_gain_curve"][: k + 1]]
            std_maps: np.ndarray = self._fim_cache_land["per_step_std_maps"]
            step_idx = min(k, len(std_maps) - 1)
            final_trace = float(curve[-1].trace_uncertainty)
            final_red = float(curve[-1].uncertainty_reduction_pct)
            return SensorOptimizeResponse(
                budget_k=k,
                exclude_water=True,
                n_existing_stations=int(self._fim_cache_land["n_existing_stations"]),
                n_wind_regimes=int(self._fim_cache_land["n_wind_regimes"]),
                n_candidates_evaluated=int(self._fim_cache_land["n_candidates_evaluated"]),
                baseline_trace_uncertainty=float(self._fim_cache_land["baseline_trace_uncertainty"]),
                final_trace_uncertainty=final_trace,
                total_uncertainty_reduction_pct=final_red,
                solve_time_ms=round((time.perf_counter() - t0) * 1000.0, 2),
                recommendations=recs,
                fisher_gain_curve=curve,
                posterior_uncertainty_grid=[round(float(v), 4) for v in std_maps[step_idx]],
            )

        if self._fim_cache_all is None:
            self._fim_cache_all = optimize_sensor_placement(
                self.grid, self.stations_df, self.meteo_df, budget_k=15, exclude_water=False
            )
        res = self._fim_cache_all
        recs = [
            SensorRecommendationSchema(
                rank=r.rank,
                cell_index=r.cell_index,
                grid_i=r.grid_i,
                grid_j=r.grid_j,
                lat=r.lat,
                lon=r.lon,
                district=r.district,
                marginal_fisher_gain=r.marginal_fisher_gain,
                cumulative_logdet_gain=r.cumulative_logdet_gain,
                cumulative_uncertainty_reduction_pct=r.cumulative_uncertainty_reduction_pct,
            )
            for r in res.recommendations[:k]
        ]
        curve = [FisherGainPointSchema(**pt) for pt in res.fisher_gain_curve[: k + 1]]
        step_idx = min(k, len(res.per_step_std_maps) - 1)
        return SensorOptimizeResponse(
            budget_k=k,
            exclude_water=False,
            n_existing_stations=res.n_existing_stations,
            n_wind_regimes=res.n_wind_regimes,
            n_candidates_evaluated=res.n_candidates_evaluated,
            baseline_trace_uncertainty=res.baseline_trace_uncertainty,
            final_trace_uncertainty=float(curve[-1].trace_uncertainty),
            total_uncertainty_reduction_pct=float(curve[-1].uncertainty_reduction_pct),
            solve_time_ms=round((time.perf_counter() - t0) * 1000.0, 2),
            recommendations=recs,
            fisher_gain_curve=curve,
            posterior_uncertainty_grid=[round(float(v), 4) for v in res.per_step_std_maps[step_idx]],
        )

    def audit_site(self, lat: float, lon: float, hour_index: int = 0) -> SiteAuditResponse:
        """Wind-Aware Site Audit for any WGS84 coordinate inside Inner & Greater Hanoi."""
        if not self.grid.in_bounds(lat, lon):
            raise ValueError(
                f"Tọa độ ({lat:.4f}, {lon:.4f}) nằm ngoài vùng tính toán Hà Nội "
                f"(vĩ độ {self.grid.lat_min}–{self.grid.lat_max}, kinh độ {self.grid.lon_min}–{self.grid.lon_max})."
            )

        safe_hour = max(0, min(hour_index, len(self._hourly_states) - 1))
        gi, gj = self.grid.latlon_to_ij(lat, lon)
        cell_k = self.grid.idx(gi, gj)
        district = self.grid.nearest_district(lat, lon)
        in_water = bool(self.water_mask[cell_k])

        # Exact bilinear interpolation of decomposed local & regional fields across all 72 hours
        h_pt = self.grid.build_observation_matrix([lat], [lon])
        total_ts = np.asarray(self.pm25_total_fields @ h_pt.T, dtype=np.float64).ravel()
        local_ts = np.asarray(self.pm25_local_fields @ h_pt.T, dtype=np.float64).ravel()
        bg_ts = np.asarray(self.pm25_bg_fields @ h_pt.T, dtype=np.float64).ravel()

        mean_pm25 = float(np.mean(total_ts))
        p90_pm25 = float(np.percentile(total_ts, 90))
        curr_pm25 = float(total_ts[safe_hour])
        exposure_pct = float(100.0 * np.mean(self.cell_mean_pm25 <= mean_pm25))

        sum_loc = float(np.sum(local_ts))
        sum_bg = float(np.sum(bg_ts))
        denom = max(sum_loc + sum_bg, 1e-9)
        local_pct = 100.0 * sum_loc / denom
        bg_pct = 100.0 * sum_bg / denom

        # Wind-regime exposure breakdown (NE monsoon: 0-90 deg, SE monsoon: 90-180 deg, calm < 0.8 m/s)
        wdir = self.win_meteo_df["wind_direction_deg"].to_numpy(dtype=np.float64)
        wspd = self.win_meteo_df["wind_speed_ms"].to_numpy(dtype=np.float64)
        ne_mask = (wdir >= 330.0) | (wdir <= 90.0)
        se_mask = (wdir > 90.0) & (wdir <= 210.0)
        calm_mask = wspd < 1.0

        ne_pm25 = float(np.mean(total_ts[ne_mask])) if np.any(ne_mask) else mean_pm25 * 1.12
        se_pm25 = float(np.mean(total_ts[se_mask])) if np.any(se_mask) else mean_pm25 * 0.78
        calm_pm25 = float(np.mean(total_ts[calm_mask])) if np.any(calm_mask) else p90_pm25

        # Dominant upwind emission direction weighted by actual Hanoi wind alignment & reconstructed S(x,y)
        sx, sy = self.grid.latlon_to_utm(lat, lon)
        dx = self.grid.cell_x - sx
        dy = self.grid.cell_y - sy
        dist = np.hypot(dx, dy)
        active = (self.emission_s > 0.05) & (dist >= 350.0) & (dist <= 13000.0)

        if np.any(active):
            bearings_rad = np.arctan2(dx[active], dy[active])  # 0=North, CW
            wind_rad = np.deg2rad(wdir)
            # Average upwind wind alignment: cos(bearing_to_source - wind_from_direction) > 0
            align = np.mean(np.maximum(0.0, np.cos(bearings_rad[:, None] - wind_rad[None, :])), axis=1)
            weights = self.emission_s[active] * (0.25 + align) / (dist[active] + 900.0)
            sin_sum = float(np.sum(weights * np.sin(bearings_rad)))
            cos_sum = float(np.sum(weights * np.cos(bearings_rad)))
            dom_deg = (math.degrees(math.atan2(sin_sum, cos_sum))) % 360.0
        else:
            # Fallback to predominant wind-from direction
            u_m = float(np.mean(self.win_meteo_df["wind_u_ms"]))
            v_m = float(np.mean(self.win_meteo_df["wind_v_ms"]))
            dom_deg = (math.degrees(math.atan2(-u_m, -v_m))) % 360.0

        dom_short, dom_sector = deg_to_compass_vi(dom_deg)
        leeward_deg = (dom_deg + 180.0) % 360.0
        leeward_short, leeward_sector = deg_to_compass_vi(leeward_deg)

        # Nearest detected emission hotspot
        inv_resp = self.get_inversion()
        nearest_hs_name = f"Khu vực {district}"
        nearest_hs_km = 0.0
        if inv_resp.hotspots:
            best_km = float("inf")
            for hs in inv_resp.hotspots:
                hx, hy = self.grid.latlon_to_utm(hs.lat, hs.lon)
                dkm = math.hypot(sx - hx, sy - hy) / 1000.0
                if dkm < best_km:
                    best_km = dkm
                    nearest_hs_name = hs.corridor_label
            nearest_hs_km = best_km

        # Fisher posterior uncertainty converted to physical PM2.5 uncertainty radius (ug/m^3)
        raw_std = float((h_pt @ self.uncertainty_std_base)[0])
        median_std = max(float(np.median(self.uncertainty_std_base)), 1e-6)
        rmse_scale = max(self.get_inversion().rmse_fit_ugm3, 3.5)
        uncertainty_radius = float(np.clip(rmse_scale * (raw_std / median_std), 2.5, 16.0))

        # Hourly profile (stride 3 -> 24 crisp points spanning 72h for Inspector chart)
        stride = max(1, len(total_ts) // 24)
        profile = [
            SiteHourlyPointSchema(
                hour_index=idx,
                ts_local_ict=self._hourly_states[idx].ts_local_ict,
                pm25_total_ugm3=round(float(total_ts[idx]), 1),
                pm25_local_ugm3=round(float(local_ts[idx]), 1),
                pm25_bg_ugm3=round(float(bg_ts[idx]), 1),
            )
            for idx in range(0, len(total_ts), stride)
        ]

        # Specific, direction-aware architectural & urban mitigation advice
        mitigation = self._build_site_mitigation(
            district=district,
            in_water=in_water,
            mean_pm25=mean_pm25,
            p90_pm25=p90_pm25,
            local_pct=local_pct,
            dom_short=dom_short,
            leeward_short=leeward_short,
            nearest_hs_name=nearest_hs_name,
            nearest_hs_km=nearest_hs_km,
        )

        return SiteAuditResponse(
            lat=round(lat, 6),
            lon=round(lon, 6),
            district=district,
            grid_cell=[gi, gj],
            in_water_zone=in_water,
            data_source=self.data_source,
            modeled_pm25_mean_ugm3=round(mean_pm25, 1),
            modeled_pm25_p90_ugm3=round(p90_pm25, 1),
            modeled_pm25_current_ugm3=round(curr_pm25, 1),
            exposure_percentile=round(exposure_pct, 1),
            risk_level_vi=_risk_level_vi(mean_pm25),
            uncertainty_radius_ugm3=round(uncertainty_radius, 1),
            seasonal_exposure=SeasonalExposureSchema(
                ne_monsoon_pm25=round(ne_pm25, 1),
                se_monsoon_pm25=round(se_pm25, 1),
                calm_inversion_pm25=round(calm_pm25, 1),
            ),
            attribution_breakdown=AttributionBreakdownSchema(
                local_upwind_pct=round(local_pct, 1),
                regional_background_pct=round(bg_pct, 1),
            ),
            dominant_upwind_direction_deg=round(dom_deg, 1),
            dominant_upwind_sector_vi=dom_sector,
            leeward_safe_sector_vi=leeward_sector,
            nearest_hotspot_name=nearest_hs_name,
            nearest_hotspot_distance_km=round(nearest_hs_km, 2),
            hourly_profile=profile,
            mitigation_recommendations=mitigation,
        )

    @staticmethod
    def _build_site_mitigation(
        district: str,
        in_water: bool,
        mean_pm25: float,
        p90_pm25: float,
        local_pct: float,
        dom_short: str,
        leeward_short: str,
        nearest_hs_name: str,
        nearest_hs_km: float,
    ) -> list[str]:
        recs: list[str] = []
        if in_water:
            recs.append(
                f"Tọa độ thuộc hành lang mặt nước ({district}): ưu tiên giữ hành lang thông gió tự nhiên "
                "và bố trí dải cây xanh ven bờ làm vùng đệm lọc bụi mịn."
            )
        if local_pct >= 28.0:
            recs.append(
                f"Nguồn nội đô đóng góp {local_pct:.0f}% (gần {nearest_hs_name}, cách {nearest_hs_km:.1f} km): "
                f"bố trí dải cây tán dày nhiều tầng chắn trực diện góc đón gió {dom_short}."
            )
        else:
            recs.append(
                f"Bụi nền khu vực chiếm ưu thế ({100.0 - local_pct:.0f}%) từ hướng {dom_short}: "
                "ưu tiên thiết kế lớp vỏ công trình kín khí và cấp khí tươi có lọc chủ động."
            )

        recs.append(
            f"Đặt cửa lấy gió tươi HVAC và không gian mở (ban công, phòng ngủ) quay về hướng khuất gió "
            f"{leeward_short} để giảm trực tiếp luồng bụi bình lưu."
        )

        if p90_pm25 >= 75.0 or mean_pm25 >= 50.0:
            recs.append(
                f"Đỉnh phơi nhiễm đạt {p90_pm25:.0f} µg/m³ (P90): khuyến nghị hệ lọc trung tâm MERV-13/HEPA H13 "
                "kết hợp tự động đóng van khí tươi vào khung cao điểm sáng (07:00–09:00) và nghịch nhiệt đêm."
            )
        else:
            recs.append(
                f"Mức phơi nhiễm trung bình {mean_pm25:.0f} µg/m³ tại {district}: đủ điều kiện thông gió tự nhiên "
                "vào khung 11:00–15:00 khi lớp biên khí quyển (PBLH) dâng cao, bổ sung lọc MERV-11 khi gió mùa Đông Bắc về."
            )
        return recs


engine_service = HanoiEngineService()
