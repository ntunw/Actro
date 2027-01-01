"""Central configuration for Hanoi Inverse Advection-Diffusion PDE Engine."""

from __future__ import annotations

from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = REPO_ROOT / "data"


class Settings(BaseSettings):
    """Typed application and physical domain settings (SI-microgram units)."""

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # Project metadata
    app_name: str = "Hanoi Inverse Advection-Diffusion PDE Engine"
    app_version: str = "1.0.0"

    # Spatial domain: Inner & Greater Hanoi (WGS84 bbox)
    lat_min: float = 20.92
    lat_max: float = 21.12
    lon_min: float = 105.72
    lon_max: float = 105.94
    utm_epsg: int = 32648  # UTM Zone 48N (meters)
    nx: int = 40
    ny: int = 40

    # Physical parameterization (RFC-2026-01 Section 2)
    d_min: float = 50.0  # m^2/s background turbulent diffusivity
    kappa_d: float = 0.20  # dimensionless wind-scaled diffusivity coefficient
    v_dry_dep: float = 1.0e-3  # m/s PM2.5 dry deposition velocity
    alpha_rain: float = 1.0e-4  # s^-1 wet scavenging coefficient
    beta_rain: float = 0.75  # wet scavenging exponent
    pblh_min_m: float = 150.0  # safe lower bound [150, 2500] m
    pblh_max_m: float = 2500.0
    calm_wind_threshold_ms: float = 0.5  # m/s

    # Regularization defaults (RFC-2026-01 Section 4)
    alpha_l1: float = 0.05
    alpha_smooth: float = 0.20
    alpha_bg_smooth: float = 0.50

    # Ingestion & offline fallback
    openaq_api_key: str | None = None
    offline_mode: bool = False
    open_meteo_forecast_url: str = "https://api.open-meteo.com/v1/forecast"
    openaq_base_url: str = "https://api.openaq.org/v3"
    snapshot_path: Path = DATA_DIR / "hanoi_snapshot.parquet"
    duckdb_path: Path = DATA_DIR / "hanoi_air.duckdb"


settings = Settings()
