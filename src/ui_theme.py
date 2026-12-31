"""Unified Light Data Control Room design tokens and Plotly template registration."""

import math
from collections.abc import Sequence
from typing import Any

import plotly.graph_objects as go
import plotly.io as pio

# Core Surface & Typography Tokens
SURFACE_APP = "#F8FAFC"
SURFACE_CARD = "#FFFFFF"
SURFACE_MUTED = "#F1F5F9"
TEXT_PRIMARY = "#0F172A"
TEXT_SECONDARY = "#475569"
TEXT_MUTED = "#475569"
BORDER_SUBTLE = "#E2E8F0"
BORDER_STRONG = "#CBD5E1"

# Unified Data Series & Semantic Colors
COLOR_REF = "#0F172A"
COLOR_CQR = "#0F766E"
COLOR_BAND = "rgba(15, 118, 110, 0.14)"
COLOR_RAW = "#E11D48"
COLOR_HUMID = "rgba(37, 99, 235, 0.08)"
COLOR_AMBER = "#D97706"
COLOR_PURPLE = "#7C3AED"
COLOR_SLATE_MUTED = "#94A3B8"
COLOR_GRID = "#E2E8F0"
MAP_STYLE = "carto-positron"

FONT_FAMILY = "Inter, Segoe UI, Roboto, system-ui, sans-serif"
PLOTLY_TEMPLATE_NAME = "actro_light"

SENSOR_STATUS_META: dict[str, dict[str, Any]] = {
    "HEALTHY": {"label_vi": "Khỏe mạnh", "color": COLOR_CQR, "symbol": "circle", "size": 5},
    "SUSPECT_DRIFT": {"label_vi": "Trôi nền (lệch kéo dài)", "color": COLOR_AMBER, "symbol": "circle", "size": 4},
    "FAULT_FLATLINE": {"label_vi": "Đứng hình (kẹt giá trị)", "color": COLOR_PURPLE, "symbol": "square", "size": 7},
    "FAULT_SPIKE": {"label_vi": "Nhảy vọt bất thường", "color": COLOR_RAW, "symbol": "diamond", "size": 8},
    "OFFLINE": {"label_vi": "Mất tín hiệu / Ngoài dải", "color": COLOR_SLATE_MUTED, "symbol": "x", "size": 6},
}


def compute_map_center_zoom(
    lats: Sequence[float],
    lons: Sequence[float],
    width_px: int = 720,
    height_px: int = 410,
    padding_factor: float = 1.42,
    fallback_lat: float = 21.0285,
    fallback_lon: float = 105.8542,
    fallback_zoom: float = 10.1,
) -> tuple[float, float, float]:
    """Compute Web-Mercator center and zoom so all points fit cleanly inside the viewport."""
    valid = [
        (float(la), float(lo))
        for la, lo in zip(lats, lons, strict=False)
        if math.isfinite(float(la)) and math.isfinite(float(lo))
    ]
    if not valid:
        return fallback_lat, fallback_lon, fallback_zoom

    lat_vals = [p[0] for p in valid]
    lon_vals = [p[1] for p in valid]
    min_lat, max_lat = min(lat_vals), max(lat_vals)
    min_lon, max_lon = min(lon_vals), max(lon_vals)

    center_lat = (min_lat + max_lat) / 2.0
    center_lon = (min_lon + max_lon) / 2.0

    lat_span = max((max_lat - min_lat) * padding_factor, 0.04)
    lon_span = max((max_lon - min_lon) * padding_factor, 0.04)

    def _lat_to_merc_y(lat_deg: float) -> float:
        lat_rad = math.radians(max(-85.0, min(85.0, lat_deg)))
        return math.log(math.tan(math.pi / 4.0 + lat_rad / 2.0)) / (2.0 * math.pi)

    y_span = abs(_lat_to_merc_y(center_lat + lat_span / 2.0) - _lat_to_merc_y(center_lat - lat_span / 2.0))
    x_span = lon_span / 360.0

    # Tile size 512px is standard for MapLibre / Scattermap zoom calculation.
    zoom_x = math.log2((width_px / 512.0) / max(x_span, 1e-6))
    zoom_y = math.log2((height_px / 512.0) / max(y_span, 1e-6))
    zoom = max(8.5, min(12.2, min(zoom_x, zoom_y)))
    return round(center_lat, 5), round(center_lon, 5), round(zoom, 2)


def register_actro_plotly_template() -> str:
    """Register and return the unified ``actro_light`` Plotly template."""
    template = go.layout.Template(
        layout=go.Layout(
            font={"family": FONT_FAMILY, "color": TEXT_PRIMARY, "size": 12},
            paper_bgcolor=SURFACE_CARD,
            plot_bgcolor=SURFACE_CARD,
            colorway=[COLOR_CQR, COLOR_REF, COLOR_RAW, COLOR_AMBER, COLOR_PURPLE, COLOR_SLATE_MUTED],
            title={
                "font": {"family": FONT_FAMILY, "size": 14, "color": TEXT_PRIMARY},
                "x": 0.0,
                "xanchor": "left",
            },
            hoverlabel={
                "bgcolor": SURFACE_CARD,
                "bordercolor": BORDER_STRONG,
                "font": {"family": FONT_FAMILY, "size": 12, "color": TEXT_PRIMARY},
            },
            xaxis={
                "showgrid": False,
                "linecolor": BORDER_SUBTLE,
                "linewidth": 1,
                "zeroline": False,
                "tickfont": {"color": TEXT_SECONDARY, "size": 11},
                "title": {"font": {"color": TEXT_SECONDARY, "size": 12}},
                "automargin": True,
            },
            yaxis={
                "showgrid": True,
                "gridcolor": COLOR_GRID,
                "gridwidth": 1,
                "zeroline": False,
                "showline": False,
                "tickfont": {"color": TEXT_SECONDARY, "size": 11},
                "title": {"font": {"color": TEXT_SECONDARY, "size": 12}},
                "automargin": True,
            },
            legend={
                "orientation": "h",
                "yanchor": "bottom",
                "y": 1.02,
                "xanchor": "left",
                "x": 0.0,
                "bgcolor": "rgba(255,255,255,0)",
                "font": {"size": 11.5, "color": TEXT_SECONDARY},
            },
        )
    )
    pio.templates[PLOTLY_TEMPLATE_NAME] = template
    return PLOTLY_TEMPLATE_NAME


register_actro_plotly_template()
