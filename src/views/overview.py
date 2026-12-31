"""Screen 1: Executive Overview (KPI strip, Carto Positron map, cohort health table)."""

import html
from typing import Any

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from src.ui_data import STATION_TYPE_COMPACT_VI, STATION_TYPE_VI
from src.ui_helpers import (
    COLOR_AMBER,
    COLOR_CQR,
    COLOR_RAW,
    COLOR_SLATE_MUTED,
    MAP_STYLE,
    render_kpi_card,
    shorten_station_name,
)


def render_screen_overview(artifacts: dict[str, Any]) -> None:
    """Render high-level Executive Overview across Hanoi monitoring cohorts."""
    cfg = artifacts["config"]
    fault_summary = artifacts["fault_summary"]
    stations_audit = artifacts["stations_audit"]
    report = artifacts["benchmark_report"]
    duty_sim = artifacts["duty_sim"]

    st.subheader("Tổng quan Mạng lưới Quan trắc Hà Nội")
    st.caption("Hiệu quả hiệu chuẩn AI mùa nồm ẩm, sức khỏe trạm thực địa và tối ưu đầu tư hạ tầng.")

    target_cohort = str(cfg["calibration"]["target_cohort"])
    active_ref_ids = {int(s) for s in cfg["decision_engine"]["placement"]["active_reference_sensor_ids"]}
    cohort_active_df = fault_summary.loc[fault_summary["cohort"] == target_cohort].copy()
    total_ref_stations = int((stations_audit["station_type"] == "REFERENCE").sum())

    wf_rh = report["track_a"]["walk_forward_high_rh"]
    raw_rh_mae = float(wf_rh["raw_sensor"]["mae"])
    cqr_rh_mae = float(wf_rh["conformal_lgbm"]["mae"])
    rh_mae_drop_pct = (raw_rh_mae - cqr_rh_mae) / raw_rh_mae * 100.0
    raw_rh_bias = float(wf_rh["raw_sensor"]["bias"])

    loso_cqr = report["track_b"]["loso_full"]["conformal_lgbm"]
    roi_base = duty_sim["roi_25_nodes_5_anchors"]

    k1, k2, k3, k4 = st.columns(4)
    with k1:
        render_kpi_card(
            "Trạm chuẩn hoạt động xuyên suốt",
            f"{len(active_ref_ids)} / {total_ref_stations} trạm",
            f"Cụm 2025–2026: {len(cohort_active_df)} trạm theo dõi",
            "warning",
        )
    with k2:
        render_kpi_card(
            "Giảm sai số Mùa Nồm (RH ≥ 85%)",
            f"-{rh_mae_drop_pct:.1f}%",
            f"MAE: {raw_rh_mae:.1f} → {cqr_rh_mae:.1f} µg/m³",
            "positive",
        )
    with k3:
        render_kpi_card(
            "Độ phủ Dải tin cậy Không gian",
            f"{float(loso_cqr['coverage_pct']):.1f}%",
            f"Mục tiêu 80% · MAE: {float(loso_cqr['mae']):.1f} µg/m³",
            "positive",
        )
    with k4:
        render_kpi_card(
            "Tiết kiệm Ngân sách 3 Năm",
            f"{float(roi_base['savings_pct']):.1f}%",
            f"Tiết kiệm ${float(roi_base['savings_usd']):,.0f} (Mạng {int(roi_base['n_target_nodes'])} trạm)",
            "positive",
        )

    col_map, col_right = st.columns([1.25, 1.0])

    active_cohort_ids = set(cohort_active_df["sensor_id"].astype(int))
    score_lookup = (
        fault_summary.assign(_is_target=fault_summary["cohort"] == target_cohort)
        .sort_values(["_is_target", "cohort", "sensor_id"], ascending=[False, True, True])
        .drop_duplicates(subset=["sensor_id"], keep="first")
        .loc[:, ["sensor_id", "health_score"]]
    )
    map_df = stations_audit.drop_duplicates(subset=["sensor_id"], keep="first").merge(
        score_lookup, on="sensor_id", how="left"
    )
    map_df["is_active_cohort"] = map_df["sensor_id"].astype(int).isin(active_cohort_ids)
    map_df["type_vi"] = map_df["station_type"].map(lambda t: STATION_TYPE_VI.get(str(t), str(t)))

    fig_map = go.Figure()
    hist_sub = map_df.loc[~map_df["is_active_cohort"]]
    if not hist_sub.empty:
        fig_map.add_trace(
            go.Scattermap(
                lat=hist_sub["lat"],
                lon=hist_sub["lon"],
                mode="markers",
                marker={"size": 9, "color": COLOR_SLATE_MUTED, "opacity": 0.72},
                name="Trạm lịch sử / Tạm ngừng",
                text=[
                    f"<b>{html.escape(str(r['name']))}</b><br>Loại: {html.escape(str(r['type_vi']))}<br>Sức khỏe: {float(r['health_score']) if pd.notna(r['health_score']) else 0.0:.1f}/100"
                    for _, r in hist_sub.iterrows()
                ],
                hoverinfo="text",
            )
        )

    act_sub = map_df.loc[map_df["is_active_cohort"]]
    if not act_sub.empty:
        fig_map.add_trace(
            go.Scattermap(
                lat=act_sub["lat"],
                lon=act_sub["lon"],
                mode="markers",
                marker={
                    "size": 15,
                    "color": act_sub["health_score"].fillna(0.0),
                    "colorscale": [[0.0, COLOR_RAW], [0.55, COLOR_AMBER], [1.0, COLOR_CQR]],
                    "cmin": 0,
                    "cmax": 100,
                    "colorbar": {"title": "Sức khỏe", "thickness": 12, "len": 0.7},
                },
                name="Cụm hoạt động 2025–2026",
                text=[
                    f"<b>{html.escape(str(r['name']))}</b><br>Loại: {html.escape(str(r['type_vi']))}<br>Sức khỏe: {float(r['health_score']) if pd.notna(r['health_score']) else 0.0:.1f}/100"
                    for _, r in act_sub.iterrows()
                ],
                hoverinfo="text",
            )
        )

    fig_map.update_layout(
        map={
            "style": MAP_STYLE,
            "center": {
                "lat": float(cfg["region"]["center_lat"]),
                "lon": float(cfg["region"]["center_lon"]),
            },
            "zoom": 10.3,
        },
        height=440,
        margin={"l": 0, "r": 0, "t": 34, "b": 0},
        legend={"orientation": "h", "yanchor": "bottom", "y": 1.01, "x": 0.0, "bgcolor": "rgba(255,255,255,0)"},
    )

    with col_map:
        st.markdown("##### Bản đồ Cụm Quan trắc Hà Nội")
        st.plotly_chart(fig_map, width="stretch")

    with col_right:
        st.markdown("##### Sức khỏe Cụm Trạm 2025–2026")
        exec_table = cohort_active_df.sort_values("health_score", ascending=False).loc[
            :, ["station_name", "station_type", "completeness_pct", "health_score"]
        ].copy()
        exec_table["station_name"] = exec_table["station_name"].map(shorten_station_name)
        exec_table["station_type"] = exec_table["station_type"].map(
            lambda t: STATION_TYPE_COMPACT_VI.get(str(t), str(t))
        )
        exec_table.columns = ["Tên trạm", "Loại", "Đầy đủ", "Điểm sức khỏe"]
        st.dataframe(
            exec_table,
            width="stretch",
            hide_index=True,
            column_config={
                "Tên trạm": st.column_config.TextColumn("Tên trạm", width="medium"),
                "Loại": st.column_config.TextColumn("Loại", width="small"),
                "Đầy đủ": st.column_config.NumberColumn("Đầy đủ", format="%.1f%%", width="small"),
                "Điểm sức khỏe": st.column_config.ProgressColumn(
                    "Điểm sức khỏe", min_value=0, max_value=100, format="%.0f", width="small"
                ),
            },
        )

        expansion_names = ", ".join(
            html.escape(str(item["name"]))
            for item in artifacts["placement_plan"].get("expansion_plan_top5", [])[:4]
        )
        n_anchors_base = int(roi_base["n_reference_anchors"])
        n_lc_base = int(roi_base["n_low_cost_nodes"])
        rh_thresh = float(cfg["quality_control"]["high_humidity_threshold"])
        st.markdown(
            f"""
            <div class="exec-callout">
                <strong>Kết luận Thực địa Chính:</strong>
                <ul style="margin: 6px 0 0 18px; padding: 0;">
                    <li>Mùa nồm ẩm (RH ≥ {rh_thresh:.0f}%) thổi phồng cảm biến giá rẻ lên <b>{raw_rh_bias:+.1f} µg/m³</b>; mô hình AI Conformal cắt giảm <b>{rh_mae_drop_pct:.1f}%</b> sai số tuyệt đối.</li>
                    <li>Mạng chuẩn hiện chỉ còn <b>{len(active_ref_ids)} trạm</b> chạy xuyên suốt cuối 2026, tạo vùng mù bất định tại {expansion_names}.</li>
                    <li>Phối hợp {n_anchors_base} trạm chuẩn neo + {n_lc_base} cảm biến AI tiết kiệm <b>{float(roi_base['savings_pct']):.1f}%</b> chi phí đầu tư &amp; vận hành trong {int(roi_base['horizon_years'])} năm.</li>
                </ul>
            </div>
            """,
            unsafe_allow_html=True,
        )
