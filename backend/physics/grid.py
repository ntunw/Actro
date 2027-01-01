"""Hanoi 40x40 UTM Zone 48N spatial grid, bilinear observation operator, and land/district helpers."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import scipy.sparse as sp
from pyproj import Transformer

from backend.config import settings


@dataclass(frozen=True)
class DistrictCentroid:
    """Representative centroid for a Hanoi urban/peri-urban district."""

    name: str
    lat: float
    lon: float


HANOI_DISTRICTS: tuple[DistrictCentroid, ...] = (
    DistrictCentroid("Hoàn Kiếm", 21.0285, 105.8542),
    DistrictCentroid("Ba Đình", 21.0355, 105.8235),
    DistrictCentroid("Đống Đa", 21.0165, 105.8270),
    DistrictCentroid("Hai Bà Trưng", 21.0065, 105.8575),
    DistrictCentroid("Cầu Giấy", 21.0333, 105.7945),
    DistrictCentroid("Thanh Xuân", 20.9945, 105.8065),
    DistrictCentroid("Tây Hồ", 21.0645, 105.8200),
    DistrictCentroid("Hoàng Mai", 20.9740, 105.8520),
    DistrictCentroid("Long Biên", 21.0410, 105.8950),
    DistrictCentroid("Nam Từ Liêm", 21.0135, 105.7580),
    DistrictCentroid("Bắc Từ Liêm", 21.0660, 105.7550),
    DistrictCentroid("Hà Đông", 20.9625, 105.7680),
    DistrictCentroid("Gia Lâm", 21.0220, 105.9280),
    DistrictCentroid("Thanh Trì", 20.9420, 105.8420),
    DistrictCentroid("Đông Anh", 21.1060, 105.8380),
    DistrictCentroid("Hoài Đức", 21.0120, 105.7280),
)

# Polyline approximate centerline of the Red River inside the Hanoi bbox (lat, lon)
_RED_RIVER_CENTERLINE: tuple[tuple[float, float], ...] = (
    (21.120, 105.765),
    (21.095, 105.800),
    (21.080, 105.830),
    (21.055, 105.852),
    (21.038, 105.862),
    (21.015, 105.870),
    (20.985, 105.886),
    (20.955, 105.902),
    (20.920, 105.915),
)


class HanoiGrid:
    """Uniform 2D Cartesian grid in UTM Zone 48N (meters) covering Inner & Greater Hanoi.

    Row-major 1D flattening: ``k(i, j) = j * nx + i``, where ``i`` runs West->East
    and ``j`` runs South->North.
    """

    def __init__(
        self,
        lat_min: float = settings.lat_min,
        lat_max: float = settings.lat_max,
        lon_min: float = settings.lon_min,
        lon_max: float = settings.lon_max,
        nx: int = settings.nx,
        ny: int = settings.ny,
        utm_epsg: int = settings.utm_epsg,
    ) -> None:
        self.lat_min = float(lat_min)
        self.lat_max = float(lat_max)
        self.lon_min = float(lon_min)
        self.lon_max = float(lon_max)
        self.nx = int(nx)
        self.ny = int(ny)
        self.n_cells = self.nx * self.ny
        self.utm_epsg = int(utm_epsg)

        self._to_utm = Transformer.from_crs("EPSG:4326", f"EPSG:{self.utm_epsg}", always_xy=True)
        self._to_wgs = Transformer.from_crs(f"EPSG:{self.utm_epsg}", "EPSG:4326", always_xy=True)

        sw_x, sw_y = self._to_utm.transform(self.lon_min, self.lat_min)
        ne_x, ne_y = self._to_utm.transform(self.lon_max, self.lat_max)
        self.x_min = float(sw_x)
        self.x_max = float(ne_x)
        self.y_min = float(sw_y)
        self.y_max = float(ne_y)

        self.dx = (self.x_max - self.x_min) / self.nx
        self.dy = (self.y_max - self.y_min) / self.ny

        self.x_centers = self.x_min + (np.arange(self.nx, dtype=np.float64) + 0.5) * self.dx
        self.y_centers = self.y_min + (np.arange(self.ny, dtype=np.float64) + 0.5) * self.dy

        xx, yy = np.meshgrid(self.x_centers, self.y_centers, indexing="xy")
        self.cell_x = xx.ravel()
        self.cell_y = yy.ravel()

        lons, lats = self._to_wgs.transform(self.cell_x, self.cell_y)
        self.cell_lon = np.asarray(lons, dtype=np.float64)
        self.cell_lat = np.asarray(lats, dtype=np.float64)

    def idx(self, i: int, j: int) -> int:
        """Map 2D cell indices (i=East, j=North) to row-major 1D index."""
        return j * self.nx + i

    def ij_from_idx(self, k: int) -> tuple[int, int]:
        """Map row-major 1D index to (i, j)."""
        return k % self.nx, k // self.nx

    def latlon_to_utm(self, lat: float, lon: float) -> tuple[float, float]:
        """Project WGS84 (lat, lon) to UTM 48N (x, y) in meters."""
        x, y = self._to_utm.transform(lon, lat)
        return float(x), float(y)

    def utm_to_latlon(self, x: float, y: float) -> tuple[float, float]:
        """Project UTM 48N (x, y) in meters to WGS84 (lat, lon)."""
        lon, lat = self._to_wgs.transform(x, y)
        return float(lat), float(lon)

    def in_bounds(self, lat: float, lon: float) -> bool:
        """Return True if WGS84 coordinate lies within the Hanoi modeling domain."""
        return self.lat_min <= lat <= self.lat_max and self.lon_min <= lon <= self.lon_max

    def latlon_to_ij(self, lat: float, lon: float) -> tuple[int, int]:
        """Map WGS84 (lat, lon) to nearest grid cell (i, j) clamped inside domain."""
        x, y = self.latlon_to_utm(lat, lon)
        i = int(np.clip(np.floor((x - self.x_min) / self.dx), 0, self.nx - 1))
        j = int(np.clip(np.floor((y - self.y_min) / self.dy), 0, self.ny - 1))
        return i, j

    def build_observation_matrix(
        self,
        lats: np.ndarray | list[float],
        lons: np.ndarray | list[float],
    ) -> sp.csr_matrix:
        """Build bilinear interpolation observation matrix H of shape (M, N).

        Each row corresponds to one station and sums strictly to 1.0 using
        the 4 surrounding grid cell centers (RFC-2026-01 Section 4.1).
        """
        lat_arr = np.asarray(lats, dtype=np.float64)
        lon_arr = np.asarray(lons, dtype=np.float64)
        m_count = len(lat_arr)
        if m_count == 0:
            return sp.csr_matrix((0, self.n_cells), dtype=np.float64)

        xs, ys = self._to_utm.transform(lon_arr, lat_arr)
        xs = np.asarray(xs, dtype=np.float64)
        ys = np.asarray(ys, dtype=np.float64)

        fx = np.clip((xs - (self.x_min + 0.5 * self.dx)) / self.dx, 0.0, self.nx - 1.0)
        fy = np.clip((ys - (self.y_min + 0.5 * self.dy)) / self.dy, 0.0, self.ny - 1.0)

        i0 = np.minimum(np.floor(fx).astype(np.int64), self.nx - 2)
        j0 = np.minimum(np.floor(fy).astype(np.int64), self.ny - 2)
        tx = fx - i0
        ty = fy - j0

        rows = np.repeat(np.arange(m_count, dtype=np.int64), 4)
        c00 = j0 * self.nx + i0
        c10 = j0 * self.nx + (i0 + 1)
        c01 = (j0 + 1) * self.nx + i0
        c11 = (j0 + 1) * self.nx + (i0 + 1)
        cols = np.column_stack([c00, c10, c01, c11]).ravel()

        w00 = (1.0 - tx) * (1.0 - ty)
        w10 = tx * (1.0 - ty)
        w01 = (1.0 - tx) * ty
        w11 = tx * ty
        vals = np.column_stack([w00, w10, w01, w11]).ravel()

        return sp.csr_matrix((vals, (rows, cols)), shape=(m_count, self.n_cells), dtype=np.float64)

    def water_mask(self) -> np.ndarray:
        """Return boolean mask (True = water body: Red River channel or West Lake).

        Used to exclude infeasible sensor installation cells during D-Optimal placement.
        """
        mask = np.zeros(self.n_cells, dtype=bool)

        # West Lake (Hồ Tây) ellipse in UTM meters
        wl_x, wl_y = self.latlon_to_utm(21.0575, 105.8225)
        dx_wl = (self.cell_x - wl_x) / 1450.0
        dy_wl = (self.cell_y - wl_y) / 1250.0
        mask |= (dx_wl * dx_wl + dy_wl * dy_wl) <= 1.0

        # Red River (Sông Hồng) corridor (~600m half-width along centerline segments)
        river_pts = np.array([self.latlon_to_utm(lat, lon) for lat, lon in _RED_RIVER_CENTERLINE])
        pts = np.column_stack([self.cell_x, self.cell_y])
        min_dist_sq = np.full(self.n_cells, np.inf, dtype=np.float64)
        for seg_idx in range(len(river_pts) - 1):
            a = river_pts[seg_idx]
            b = river_pts[seg_idx + 1]
            ab = b - a
            ab_len_sq = float(np.dot(ab, ab))
            if ab_len_sq <= 0.0:
                continue
            t = np.clip(((pts - a) @ ab) / ab_len_sq, 0.0, 1.0)
            proj = a + np.outer(t, ab)
            dist_sq = np.sum((pts - proj) ** 2, axis=1)
            min_dist_sq = np.minimum(min_dist_sq, dist_sq)

        mask |= min_dist_sq <= (620.0**2)
        return mask

    def nearest_district(self, lat: float, lon: float) -> str:
        """Return the closest Hanoi district name for a WGS84 coordinate."""
        x, y = self.latlon_to_utm(lat, lon)
        best_name = HANOI_DISTRICTS[0].name
        best_d2 = float("inf")
        for district in HANOI_DISTRICTS:
            dx_m, dy_m = self.latlon_to_utm(district.lat, district.lon)
            d2 = (x - dx_m) ** 2 + (y - dy_m) ** 2
            if d2 < best_d2:
                best_d2 = d2
                best_name = district.name
        return best_name

    def cell_bounds_wgs84(self, k: int) -> list[list[float]]:
        """Return closed GeoJSON polygon ring [[lon, lat], ...] for cell k."""
        i, j = self.ij_from_idx(k)
        x0 = self.x_min + i * self.dx
        x1 = x0 + self.dx
        y0 = self.y_min + j * self.dy
        y1 = y0 + self.dy
        corners_utm = [(x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0)]
        ring: list[list[float]] = []
        for cx, cy in corners_utm:
            lon, lat = self._to_wgs.transform(cx, cy)
            ring.append([round(float(lon), 6), round(float(lat), 6)])
        return ring
