"""Shared utility helpers for configuration, timestamps, geometry, IDW, and model integrity."""

import hashlib
import math
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd

from src import load_config

DEFAULT_CHECKSUMS_PATH = Path("models/checksums.sha256")
EARTH_RADIUS_KM = 6371.0088


def resolve_config(config: dict[str, Any] | str | Path) -> dict[str, Any]:
    """Load YAML config when a path is provided, or return config dictionary directly."""
    if isinstance(config, dict):
        return config
    return load_config(config)


def to_utc_ns(values: Any) -> pd.Series:
    """Normalize datetime values strictly to timezone-aware ``datetime64[ns, UTC]``."""
    return pd.to_datetime(values, utc=True).astype("datetime64[ns, UTC]")


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Compute great-circle Haversine distance in kilometers between two WGS84 points."""
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lambda = math.radians(lon2 - lon1)

    a = (
        math.sin(d_phi / 2.0) ** 2
        + math.cos(phi1) * math.cos(phi2) * (math.sin(d_lambda / 2.0) ** 2)
    )
    a = min(1.0, max(0.0, a))
    c = 2.0 * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))
    return EARTH_RADIUS_KM * c


def haversine_km_vectorized(
    lat: np.ndarray,
    lon: np.ndarray,
    ref_lat: float,
    ref_lon: float,
) -> np.ndarray:
    """Vectorized Haversine distance in kilometers from arrays of points to a reference coordinate."""
    lat_rad = np.deg2rad(np.asarray(lat, dtype="float64"))
    lon_rad = np.deg2rad(np.asarray(lon, dtype="float64"))
    r_lat_rad = np.deg2rad(ref_lat)
    r_lon_rad = np.deg2rad(ref_lon)
    d_lat = lat_rad - r_lat_rad
    d_lon = lon_rad - r_lon_rad
    a = np.sin(d_lat / 2.0) ** 2 + np.cos(r_lat_rad) * np.cos(lat_rad) * (np.sin(d_lon / 2.0) ** 2)
    a = np.clip(a, 0.0, 1.0)
    c = 2.0 * np.arctan2(np.sqrt(a), np.sqrt(1.0 - a))
    return EARTH_RADIUS_KM * c


def compute_idw_spatial_stats(
    mat: np.ndarray,
    dists: np.ndarray,
    idw_offset_km: float,
    idw_power: float,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Compute IDW estimate, nearest neighbor PM2.5/dist, active count, and neighbor std.

    Args:
        mat: 2D array of shape ``(n_timestamps, n_neighbors)`` with NaN for missing readings.
        dists: 1D array of shape ``(n_neighbors,)`` holding Haversine distances in km.
        idw_offset_km: Smoothing offset added to distances before exponentiation.
        idw_power: Inverse-distance exponent.

    Returns:
        Tuple ``(idw_vals, nearest_pm, nearest_dist, counts, neigh_std)``.
    """
    n_rows = mat.shape[0]
    weights = 1.0 / np.power(dists + idw_offset_km, idw_power)
    valid_mask = ~np.isnan(mat)
    counts = valid_mask.sum(axis=1).astype("int64")

    idw_vals = np.full(n_rows, np.nan, dtype="float64")
    nearest_pm = np.full(n_rows, np.nan, dtype="float64")
    nearest_dist = np.full(n_rows, np.nan, dtype="float64")
    neigh_std = np.full(n_rows, np.nan, dtype="float64")

    has_one = counts >= 1
    if has_one.any():
        mat_1 = mat[has_one]
        vm_1 = valid_mask[has_one]
        w_mat = np.where(vm_1, weights[None, :], 0.0)
        idw_vals[has_one] = np.sum(np.where(vm_1, mat_1 * w_mat, 0.0), axis=1) / np.sum(
            w_mat, axis=1
        )
        d_mat = np.where(vm_1, dists[None, :], np.inf)
        nearest_idx = np.argmin(d_mat, axis=1)
        row_ar = np.arange(len(mat_1))
        nearest_dist[has_one] = d_mat[row_ar, nearest_idx]
        nearest_pm[has_one] = mat_1[row_ar, nearest_idx]

    has_two = counts >= 2
    if has_two.any():
        neigh_std[has_two] = np.nanstd(mat[has_two], axis=1, ddof=1)

    return idw_vals, nearest_pm, nearest_dist, counts, neigh_std


def compute_file_sha256(file_path: str | Path) -> str:
    """Compute hexadecimal SHA-256 digest for a file on disk."""
    path = Path(file_path)
    digest = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _normalize_manifest_key(file_path: Path) -> str:
    """Normalize manifest key as POSIX path relative to cwd when possible."""
    resolved = file_path.resolve()
    try:
        return resolved.relative_to(Path.cwd().resolve()).as_posix()
    except ValueError:
        return file_path.as_posix()


def parse_checksum_manifest(checksums_path: str | Path) -> dict[str, str]:
    """Parse a sha256sum-style manifest mapping normalized path/filename to lowercase digest."""
    manifest_path = Path(checksums_path)
    entries: dict[str, str] = {}
    for raw_line in manifest_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split(maxsplit=1)
        if len(parts) != 2:
            raise ValueError(f"Malformed checksum line in {manifest_path}: {raw_line!r}")
        digest_hex, target = parts[0].strip().lower(), parts[1].strip().lstrip("*")
        entries[Path(target).as_posix()] = digest_hex
    return entries


def write_model_checksums(
    model_paths: list[str | Path],
    checksums_path: str | Path = DEFAULT_CHECKSUMS_PATH,
) -> Path:
    """Write a deterministic SHA-256 manifest for trained model artifacts."""
    manifest_path = Path(checksums_path)
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    lines: list[str] = []
    for mp in sorted((Path(p) for p in model_paths), key=_normalize_manifest_key):
        if not mp.is_file():
            raise FileNotFoundError(f"Model file not found for checksumming: {mp}")
        digest_hex = compute_file_sha256(mp)
        lines.append(f"{digest_hex}  {_normalize_manifest_key(mp)}")
    manifest_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return manifest_path


def load_verified_joblib(
    model_path: str | Path,
    checksums_path: str | Path = DEFAULT_CHECKSUMS_PATH,
    require_manifest: bool = True,
) -> Any:
    """Load a joblib artifact after verifying its SHA-256 digest against the manifest.

    If ``checksums_path`` exists, verification is always enforced strictly and raises
    ``ValueError`` on a missing entry or digest mismatch. When ``require_manifest=True``,
    a missing manifest raises ``FileNotFoundError``.
    """
    path = Path(model_path)
    if not path.is_file():
        raise FileNotFoundError(f"Model artifact not found: {path}")

    manifest_path = Path(checksums_path)
    if manifest_path.is_file():
        entries = parse_checksum_manifest(manifest_path)
        rel_key = _normalize_manifest_key(path)
        expected_hex = entries.get(rel_key) or entries.get(path.as_posix()) or entries.get(path.name)
        if expected_hex is None:
            raise ValueError(
                f"Model {rel_key!r} is missing from checksum manifest {manifest_path}."
            )
        actual_hex = compute_file_sha256(path)
        if actual_hex.lower() != expected_hex.lower():
            raise ValueError(
                f"SHA-256 mismatch for model {path}: expected {expected_hex}, got {actual_hex}."
            )
    elif require_manifest:
        raise FileNotFoundError(f"Required model checksum manifest not found: {manifest_path}")

    return joblib.load(path)
