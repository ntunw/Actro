"""Air Sensor Control System — Modular Light Executive SaaS Dashboard Entrypoint."""

from typing import Any

import streamlit as st

from src.ui_data import (
    NAV_SCREENS,
    cached_retrain_status,
    load_cached_artifacts,
    load_cached_models,
)
from src.ui_helpers import inject_executive_css
from src.views import (
    render_screen_calibration,
    render_screen_decision,
    render_screen_fault_diagnosis,
    render_screen_overview,
    render_screen_stress_lab,
)

st.set_page_config(
    page_title="Air Sensor Control System — Hệ thống Quan trắc & Hiệu chuẩn PM2.5 Hà Nội",
    layout="wide",
    initial_sidebar_state="collapsed",
)
inject_executive_css()


def _render_top_bar(artifacts: dict[str, Any]) -> str:
    """Render compact SaaS Top Bar with status pills and 5-screen horizontal navigation."""
    gold_df = artifacts["gold_df"]
    monitor_res = cached_retrain_status("config.yaml")

    latest_cov = float(monitor_res["latest_window_coverage"]) * 100.0
    hours_label = f"{len(gold_df):,}".replace(",", ".") + " giờ dữ liệu thật"
    if monitor_res["retrain_required"]:
        status_badge = f'<span class="exec-pill-warn">CẦN HUẤN LUYỆN LẠI · {latest_cov:.1f}%</span>'
    else:
        status_badge = f'<span class="exec-pill-ok">ỔN ĐỊNH · Độ phủ {latest_cov:.1f}%</span>'

    col_brand, col_badges = st.columns([2.2, 1.0])
    with col_brand:
        st.markdown(
            '<div class="exec-topbar-brand">Air Sensor Control System</div>'
            '<div class="exec-topbar-sub">Giám sát Thực địa · Hiệu chuẩn Conformal Mùa Nồm · Quy hoạch Mạng lưới PM2.5 Hà Nội</div>',
            unsafe_allow_html=True,
        )
    with col_badges:
        st.markdown(
            f'<div class="exec-topbar-badges">'
            f'<span class="exec-pill-neutral">{hours_label}</span>'
            f"{status_badge}"
            f"</div>",
            unsafe_allow_html=True,
        )

    selected_screen = st.segmented_control(
        "Điều hướng hệ thống:",
        options=NAV_SCREENS,
        default=NAV_SCREENS[0],
        required=True,
        key="nav_screen",
        label_visibility="collapsed",
        width="stretch",
    )
    return str(selected_screen or NAV_SCREENS[0])


def main() -> None:
    """Main Streamlit Control Room dashboard entrypoint."""
    artifacts = load_cached_artifacts("config.yaml")
    models = load_cached_models("config.yaml")

    selected_screen = _render_top_bar(artifacts)

    if selected_screen == NAV_SCREENS[0]:
        render_screen_overview(artifacts)
    elif selected_screen == NAV_SCREENS[1]:
        render_screen_calibration(artifacts)
    elif selected_screen == NAV_SCREENS[2]:
        render_screen_fault_diagnosis(artifacts)
    elif selected_screen == NAV_SCREENS[3]:
        render_screen_decision(artifacts)
    else:
        render_screen_stress_lab(artifacts, models)


if __name__ == "__main__":
    main()
