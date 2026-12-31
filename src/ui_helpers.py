"""Lightweight UI styling, Vietnamese feature localization, and Plotly helpers for Actro."""

import html
from pathlib import Path
from typing import Literal

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from src.ui_theme import (
    BORDER_STRONG,
    COLOR_AMBER,
    COLOR_BAND,
    COLOR_CQR,
    COLOR_GRID,
    COLOR_HUMID,
    COLOR_PURPLE,
    COLOR_RAW,
    COLOR_REF,
    COLOR_SLATE_MUTED,
    FONT_FAMILY,
    MAP_STYLE,
    PLOTLY_TEMPLATE_NAME,
    SENSOR_STATUS_META,
    SURFACE_CARD,
    TEXT_PRIMARY,
    compute_map_center_zoom,
    register_actro_plotly_template,
)

__all__ = [
    "COLOR_AMBER",
    "COLOR_BAND",
    "COLOR_CQR",
    "COLOR_GRID",
    "COLOR_HUMID",
    "COLOR_PURPLE",
    "COLOR_RAW",
    "COLOR_REF",
    "COLOR_SLATE_MUTED",
    "FEATURE_LABELS_VI",
    "MAP_STYLE",
    "SENSOR_STATUS_META",
    "STATION_SHORT_NAMES_VI",
    "contiguous_high_rh_spans",
    "inject_executive_css",
    "render_kpi_card",
    "resample_for_display",
    "shorten_station_name",
    "style_plotly_figure",
    "style_plotly_map",
    "translate_feature_name",
]

_STYLES_CSS_PATH = Path(__file__).resolve().parent / "assets" / "styles.css"

FEATURE_LABELS_VI: dict[str, str] = {
    "pm25_raw": "PM2.5 đo thô tại cảm biến",
    "pm25_roll_mean_6h": "PM2.5 trung bình 6 giờ trước",
    "pm25_roll_std_6h": "Độ biến động PM2.5 6 giờ trước",
    "pm25_roll_mean_24h": "PM2.5 trung bình 24 giờ trước",
    "pm25_lag_1h": "PM2.5 giờ liền trước",
    "pm25_lag_3h": "PM2.5 cách đây 3 giờ",
    "pm25_lag_6h": "PM2.5 cách đây 6 giờ",
    "pm25_lag_24h": "PM2.5 cùng giờ hôm qua (24h)",
    "pm25_x_rh": "Tương tác PM2.5 × Độ ẩm (%)",
    "pm25_x_hygro": "Tương tác PM2.5 × Hệ số hút ẩm",
    "pm25_minus_cams": "Chênh lệch đo thô vs Nền vệ tinh CAMS",
    "temperature_2m": "Nhiệt độ không khí (°C)",
    "relative_humidity_2m": "Độ ẩm không khí (%)",
    "dew_point_2m": "Nhiệt độ điểm sương (°C)",
    "dew_point_depression": "Độ chênh nhiệt độ - điểm sương (nguy cơ nồm)",
    "is_high_humidity": "Cờ ngày nồm ẩm (RH ≥ 85%)",
    "hygroscopic_factor": "Hệ số phồng hạt hút ẩm",
    "surface_pressure": "Áp suất khí quyển (hPa)",
    "precipitation": "Lượng mưa theo giờ (mm)",
    "wind_u": "Thành phần gió Đông–Tây",
    "wind_v": "Thành phần gió Bắc–Nam",
    "rh_delta_1h": "Biến thiên độ ẩm 1 giờ",
    "rh_delta_3h": "Biến thiên độ ẩm 3 giờ",
    "temp_delta_3h": "Biến thiên nhiệt độ 3 giờ",
    "hour_sin": "Chu kỳ giờ trong ngày (Sin)",
    "hour_cos": "Chu kỳ giờ trong ngày (Cos)",
    "doy_sin": "Chu kỳ mùa trong năm (Sin)",
    "doy_cos": "Chu kỳ mùa trong năm (Cos)",
    "is_weekend": "Cờ cuối tuần",
    "cams_pm2_5": "Nền bụi mịn vệ tinh CAMS",
    "cams_pm10": "Nền bụi thô vệ tinh CAMS (PM10)",
    "cams_dust": "Bụi khoáng khu vực CAMS",
    "cams_aerosol_optical_depth": "Độ dày quang học khí dung (AOD)",
    "cams_pm_ratio": "Tỷ lệ bụi mịn PM2.5 / PM10 (CAMS)",
    "dist_to_center_km": "Khoảng cách tới trung tâm Hà Nội (km)",
    "ref_idw_pm25": "Nội suy cụm trạm chuẩn lân cận (IDW)",
    "ref_nearest_pm25": "Nồng độ trạm chuẩn gần nhất",
    "ref_nearest_dist_km": "Khoảng cách tới trạm chuẩn gần nhất (km)",
    "active_ref_neighbors_count": "Số trạm chuẩn hoạt động lân cận",
    "ref_neighbors_std": "Độ phân tán giữa các trạm chuẩn",
    "cams_minus_idw": "Chênh lệch CAMS vs Mạng lưới mặt đất",
    "ref_nearest_minus_idw": "Độ dốc không gian cục bộ",
}

STATION_SHORT_NAMES_VI: dict[str, str] = {
    "Số 1 đường Giải Phóng - phường Bạch Mai - ĐHBK": "ĐHBK - Giải Phóng",
    "Công viên Nhân Chính - Khuất Duy Tiến": "CV Nhân Chính",
    "Số 46, phố Lưu Quang Vũ": "46 Lưu Quang Vũ",
    "Minh Khai - Bắc Từ Liêm": "Minh Khai (BTL)",
    "556 Nguyễn Văn Cừ": "556 Nguyễn Văn Cừ",
    "Dragon": "Dragon",
}

_ALLOWED_DELTA_TYPES = {"positive", "negative", "warning", "neutral"}


def shorten_station_name(name: str) -> str:
    """Shorten verbose station names for compact dashboard tables while keeping tooltips full."""
    cleaned = str(name).strip()
    if cleaned in STATION_SHORT_NAMES_VI:
        return STATION_SHORT_NAMES_VI[cleaned]
    if len(cleaned) <= 22:
        return cleaned
    return cleaned[:20].rstrip() + "…"


def translate_feature_name(feature_name: str) -> str:
    """Translate technical snake_case feature name to clear natural Vietnamese."""
    return FEATURE_LABELS_VI.get(feature_name, feature_name)


def inject_executive_css() -> None:
    """Inject Light Data Control Room CSS from ``src/assets/styles.css``."""
    css_text = _STYLES_CSS_PATH.read_text(encoding="utf-8")
    st.markdown(f"<style>{css_text}</style>", unsafe_allow_html=True)


def render_kpi_card(
    label: str,
    value: str,
    delta_text: str = "",
    delta_type: Literal["positive", "negative", "warning", "neutral"] = "neutral",
) -> None:
    """Render an equal-height light executive KPI card with escaped text and tabular numerals."""
    safe_label = html.escape(str(label)).replace("$", "&#36;")
    safe_value = html.escape(str(value)).replace("$", "&#36;")
    safe_delta_type = delta_type if delta_type in _ALLOWED_DELTA_TYPES else "neutral"
    delta_html = ""
    if delta_text:
        safe_delta = html.escape(str(delta_text)).replace("$", "&#36;")
        delta_html = f'<div class="exec-kpi-delta exec-delta-{safe_delta_type}">{safe_delta}</div>'
    st.markdown(
        f"""
        <div class="exec-kpi-card">
            <div class="exec-kpi-label">{safe_label}</div>
            <div class="exec-kpi-value">{safe_value}</div>
            {delta_html}
        </div>
        """,
        unsafe_allow_html=True,
    )


def style_plotly_figure(
    fig: go.Figure,
    height: int = 390,
    xaxis_title: str = "",
    yaxis_title: str = "",
    title: str | None = None,
    show_legend: bool = True,
) -> go.Figure:
    """Apply unified ``actro_light`` Control Room template and safe margins to any Plotly figure."""
    register_actro_plotly_template()
    top_margin = 76 if (title and show_legend) else (52 if (title or show_legend) else 20)
    fig.update_layout(
        template=PLOTLY_TEMPLATE_NAME,
        paper_bgcolor=SURFACE_CARD,
        plot_bgcolor=SURFACE_CARD,
        font={"family": FONT_FAMILY, "color": TEXT_PRIMARY, "size": 12},
        title={"text": title, "font": {"size": 14, "color": TEXT_PRIMARY}, "x": 0.0, "y": 0.96} if title else None,
        height=height,
        margin={"l": 16, "r": 24, "t": top_margin, "b": 28},
        showlegend=show_legend,
        hoverlabel={
            "bgcolor": SURFACE_CARD,
            "bordercolor": BORDER_STRONG,
            "font": {"family": FONT_FAMILY, "size": 12, "color": TEXT_PRIMARY},
        },
        legend={
            "orientation": "h",
            "yanchor": "bottom",
            "y": 1.02,
            "xanchor": "left",
            "x": 0.0,
            "bgcolor": "rgba(255,255,255,0)",
        },
        xaxis={
            "title": xaxis_title,
            "showgrid": False,
            "linecolor": COLOR_GRID,
            "zeroline": False,
            "automargin": True,
        },
        yaxis={
            "title": yaxis_title,
            "showgrid": True,
            "gridcolor": COLOR_GRID,
            "gridwidth": 1,
            "zeroline": False,
            "showline": False,
            "automargin": True,
        },
    )
    return fig


def style_plotly_map(
    fig: go.Figure,
    lats: list[float],
    lons: list[float],
    height: int = 430,
    width_hint_px: int = 720,
    padding_factor: float = 1.45,
    fallback_lat: float = 21.0285,
    fallback_lon: float = 105.8542,
) -> go.Figure:
    """Apply unified ``actro_light`` template, crisp hoverlabel, and auto-fit bounds to Scattermap."""
    register_actro_plotly_template()
    center_lat, center_lon, zoom = compute_map_center_zoom(
        lats,
        lons,
        width_px=width_hint_px,
        height_px=height,
        padding_factor=padding_factor,
        fallback_lat=fallback_lat,
        fallback_lon=fallback_lon,
    )
    fig.update_layout(
        template=PLOTLY_TEMPLATE_NAME,
        paper_bgcolor=SURFACE_CARD,
        font={"family": FONT_FAMILY, "color": TEXT_PRIMARY, "size": 12},
        hoverlabel={
            "bgcolor": SURFACE_CARD,
            "bordercolor": BORDER_STRONG,
            "font": {"family": FONT_FAMILY, "size": 12, "color": TEXT_PRIMARY},
        },
        map={
            "style": MAP_STYLE,
            "center": {"lat": center_lat, "lon": center_lon},
            "zoom": zoom,
        },
        height=height,
        margin={"l": 0, "r": 0, "t": 36, "b": 0},
        legend={
            "orientation": "h",
            "yanchor": "bottom",
            "y": 1.02,
            "xanchor": "left",
            "x": 0.0,
            "bgcolor": "rgba(255,255,255,0)",
            "font": {"size": 11.5, "color": TEXT_PRIMARY},
        },
    )
    return fig


def contiguous_high_rh_spans(
    df: pd.DataFrame,
    rh_threshold: float,
    step_hours: int = 1,
) -> list[tuple[pd.Timestamp, pd.Timestamp]]:
    """Merge consecutive high-humidity rows into contiguous rectangles for fast clean shading."""
    if df.empty or "relative_humidity_2m" not in df.columns:
        return []
    sub = df.sort_values("timestamp_utc").reset_index(drop=True)
    is_humid = (sub["relative_humidity_2m"] >= rh_threshold).to_numpy()
    ts = sub["timestamp_utc"].to_numpy()
    spans: list[tuple[pd.Timestamp, pd.Timestamp]] = []
    start_idx: int | None = None
    for i, flag in enumerate(is_humid):
        if flag and start_idx is None:
            start_idx = i
        elif not flag and start_idx is not None:
            spans.append(
                (pd.Timestamp(ts[start_idx]), pd.Timestamp(ts[i - 1]) + pd.Timedelta(hours=step_hours))
            )
            start_idx = None
    if start_idx is not None:
        spans.append(
            (pd.Timestamp(ts[start_idx]), pd.Timestamp(ts[-1]) + pd.Timedelta(hours=step_hours))
        )
    return spans


def resample_for_display(
    df: pd.DataFrame,
    resolution_mode: str,
    numeric_cols: list[str],
) -> tuple[pd.DataFrame, str, int]:
    """Resample time-series smoothly when >21 days while preserving outage gaps as NaN."""
    if df.empty:
        return df, "1 giờ", 1
    ordered = df.sort_values("timestamp_utc").copy()
    if resolution_mode == "Chi tiết từng giờ":
        return ordered, "1 giờ", 1

    span_days = (ordered["timestamp_utc"].max() - ordered["timestamp_utc"].min()).total_seconds() / 86400.0
    if span_days <= 21.0:
        return ordered, "1 giờ", 1

    if span_days <= 120.0:
        freq, label, step_h = "6h", "Trung bình 6 giờ", 6
    else:
        freq, label, step_h = "1D", "Trung bình ngày (24h)", 24

    avail_cols = [c for c in numeric_cols if c in ordered.columns]
    # Keep interior NaN rows on the regular grid so Plotly breaks lines honestly across outages.
    resampled = (
        ordered.set_index("timestamp_utc")[avail_cols]
        .resample(freq)
        .mean()
        .reset_index()
    )
    return resampled, label, step_h
