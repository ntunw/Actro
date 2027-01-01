"""Curated catalog of real Hanoi OpenAQ v3 monitoring stations and emission corridors."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from backend.physics.grid import HanoiGrid


@dataclass(frozen=True)
class HanoiStation:
    """Real Hanoi air quality monitoring station coordinate metadata."""

    station_id: str
    name: str
    district: str
    lat: float
    lon: float
    station_type: str = "reference"


# 18 authentic Hanoi OpenAQ v3 station locations distributed across Inner & Greater Hanoi
# (verified against OpenAQ v3 Hanoi station registry inside lat 20.92..21.12, lon 105.72..105.94).
HANOI_OPENAQ_STATIONS: tuple[HanoiStation, ...] = (
    HanoiStation("7772104", "Cung thiếu nhi", "Hoàn Kiếm", 21.0284, 105.8556),
    HanoiStation("7771996", "Hàng Đậu", "Ba Đình", 21.0399, 105.8473),
    HanoiStation("21632", "US Diplomatic Post: Hanoi", "Ba Đình", 21.0219, 105.8188),
    HanoiStation("7772032", "Số 46, phố Lưu Quang Vũ", "Cầu Giấy", 21.0152, 105.7999),
    HanoiStation("13502151", "Công viên Nhân Chính - Khuất Duy Tiến", "Thanh Xuân", 21.0031, 105.7947),
    HanoiStation("13502154", "Số 1 đường Giải Phóng - ĐHBK", "Hai Bà Trưng", 21.0052, 105.8418),
    HanoiStation("13502150", "556 Nguyễn Văn Cừ", "Long Biên", 21.0491, 105.8831),
    HanoiStation("7772087", "Minh Khai - Bắc Từ Liêm", "Bắc Từ Liêm", 21.0500, 105.7400),
    HanoiStation("7772023", "Cầu Diễn", "Nam Từ Liêm", 21.0398, 105.7652),
    HanoiStation("7771998", "Mỹ Đình", "Nam Từ Liêm", 21.0269, 105.7731),
    HanoiStation("7772088", "Phạm Văn Đồng", "Bắc Từ Liêm", 21.0500, 105.7820),
    HanoiStation("7771972", "Tây Hồ Tây", "Tây Hồ", 21.0563, 105.7974),
    HanoiStation("7772036", "Tứ Liên", "Tây Hồ", 21.0639, 105.8338),
    HanoiStation("7772004", "Tây Mỗ", "Nam Từ Liêm", 21.0058, 105.7485),
    HanoiStation("7772099", "Văn Quán", "Hà Đông", 20.9720, 105.7856),
    HanoiStation("7772073", "Khương Trung", "Thanh Xuân", 20.9949, 105.8167),
    HanoiStation("7772003", "Tân Mai", "Hoàng Mai", 20.9883, 105.8549),
    HanoiStation("7772016", "Pháp Vân", "Hoàng Mai", 20.9481, 105.8493),
)


@dataclass(frozen=True)
class HanoiEmissionCorridor:
    """Physically grounded Hanoi urban/industrial emission corridor for benchmark twin."""

    corridor_id: str
    name: str
    district: str
    waypoints: tuple[tuple[float, float], ...]  # (lat, lon) polyline or point
    peak_flux_ug_m2_s: float  # surface flux S(x,y) [ug m^-2 s^-1]
    spread_m: float  # Gaussian half-width [m]


HANOI_EMISSION_CORRIDORS: tuple[HanoiEmissionCorridor, ...] = (
    HanoiEmissionCorridor(
        corridor_id="ring_road_3",
        name="Vành đai 3 — Khuất Duy Tiến / Phạm Hùng",
        district="Thanh Xuân / Cầu Giấy",
        waypoints=((20.978, 105.818), (21.002, 105.796), (21.032, 105.782)),
        peak_flux_ug_m2_s=2.6,
        spread_m=950.0,
    ),
    HanoiEmissionCorridor(
        corridor_id="nguyen_trai_giai_phong",
        name="Trục Nguyễn Trãi — Ngã Tư Sở — Giải Phóng",
        district="Đống Đa / Hai Bà Trưng",
        waypoints=((20.982, 105.794), (21.003, 105.822), (21.002, 105.843)),
        peak_flux_ug_m2_s=2.1,
        spread_m=850.0,
    ),
    HanoiEmissionCorridor(
        corridor_id="north_red_river_industrial",
        name="Khu công nghiệp & cửa ngõ Đông Bắc — Nguyễn Văn Cừ / Gia Lâm",
        district="Long Biên",
        waypoints=((21.048, 105.886), (21.058, 105.902)),
        peak_flux_ug_m2_s=2.4,
        spread_m=1000.0,
    ),
    HanoiEmissionCorridor(
        corridor_id="bac_tu_liem_industrial",
        name="Cụm công nghiệp Minh Khai — Cầu Diễn",
        district="Bắc Từ Liêm",
        waypoints=((21.052, 105.748), (21.042, 105.762)),
        peak_flux_ug_m2_s=2.0,
        spread_m=950.0,
    ),
)


def build_hanoi_corridor_emission_field(grid: HanoiGrid) -> np.ndarray:
    """Build physically realistic Hanoi surface emission flux S(x,y) [ug m^-2 s^-1]."""
    pts = np.column_stack([grid.cell_x, grid.cell_y])
    emission = np.zeros(grid.n_cells, dtype=np.float64)

    for corridor in HANOI_EMISSION_CORRIDORS:
        wpts = np.array([grid.latlon_to_utm(lat, lon) for lat, lon in corridor.waypoints])
        if len(wpts) == 1:
            dist_sq = np.sum((pts - wpts[0]) ** 2, axis=1)
        else:
            dist_sq = np.full(grid.n_cells, np.inf, dtype=np.float64)
            for seg in range(len(wpts) - 1):
                a = wpts[seg]
                b = wpts[seg + 1]
                ab = b - a
                ab_len_sq = float(np.dot(ab, ab))
                if ab_len_sq <= 0.0:
                    continue
                t = np.clip(((pts - a) @ ab) / ab_len_sq, 0.0, 1.0)
                proj = a + np.outer(t, ab)
                dist_sq = np.minimum(dist_sq, np.sum((pts - proj) ** 2, axis=1))
        emission += corridor.peak_flux_ug_m2_s * np.exp(-0.5 * dist_sq / (corridor.spread_m**2))

    # Zero emissions directly over water bodies (Red River & West Lake)
    emission[grid.water_mask()] = 0.0
    return emission
