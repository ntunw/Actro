"""Screen 4: Greedy Station Placement Optimizer, 3-Year ROI, and Adaptive Duty-Cycling."""

import html
from typing import Any, Literal

import plotly.graph_objects as go
import streamlit as st

from src.decision_engine import compute_network_roi
from src.ui_data import cached_rank_placement
from src.ui_helpers import (
    COLOR_CQR,
    COLOR_RAW,
    COLOR_REF,
    render_kpi_card,
    style_plotly_figure,
    style_plotly_map,
)
from src.ui_theme import FONT_FAMILY


def render_screen_decision(artifacts: dict[str, Any]) -> None:
    """Render Station Placement Optimizer and 3-year ROI / Adaptive Duty-Cycling tabs."""
    cfg = artifacts["config"]
    stations_audit = artifacts["stations_audit"]
    duty_sim = artifacts["duty_sim"]

    st.subheader("Quy hoạch Mạng lưới Trạm & Bài toán Kinh tế (ROI)")
    st.caption(
        "Thuật toán tham lam giảm vùng mù bất định Conformal, bảo trì cảm biến mùa nồm và tính toán hiệu quả vốn 3 năm."
    )

    sub_place, sub_roi = st.tabs(
        ["1. Tối ưu Vị trí Trạm Mới / Phục hồi", "2. Bài toán Kinh tế (ROI) & Bảo trì Mùa Nồm"]
    )

    with sub_place:
        col_ctrl, col_map = st.columns([1.0, 1.75])
        with col_ctrl:
            mode_choice = st.radio(
                "Chiến lược quy hoạch:",
                options=["Mở rộng Quận mới", "Phục hồi Trạm cũ"],
                index=0,
            )
            w_u = st.slider(
                "Ưu tiên giảm bất định AI:",
                min_value=0.0,
                max_value=1.0,
                value=float(cfg["decision_engine"]["placement"]["uncertainty_weight"]),
                step=0.05,
            )
            w_p = round(1.0 - w_u, 2)
            st.caption(f"Trọng số Mật độ Dân cư tự động: **{w_p:.2f}** (tổng = 1.00)")
            min_spacing_km = float(cfg["decision_engine"]["placement"]["min_spacing_km"])
            is_expansion_mode = "Mở rộng" in mode_choice
            spacing_rule_html = (
                f"• Ràng buộc khoảng cách tối thiểu ≥ {min_spacing_km:.1f} km so với <b>cả trạm chuẩn hiện hữu và điểm vừa chọn</b>."
                if is_expansion_mode
                else f"• Ràng buộc khoảng cách tối thiểu ≥ {min_spacing_km:.1f} km <b>giữa các trạm cũ được chọn phục hồi</b> (giữ nguyên tọa độ trạm lịch sử)."
            )
            st.markdown(
                f"""
                <div class="exec-callout" style="margin-top: 8px;">
                    <strong>Nguyên tắc Chọn vị trí:</strong><br/>
                    • Tính độ bất định không gian Conformal [q10–q90].<br/>
                    {spacing_rule_html}<br/>
                    • Tránh mặt nước sông Hồng và Hồ Tây.
                </div>
                """,
                unsafe_allow_html=True,
            )

        mode_key: Literal["revival", "expansion"] = "expansion" if is_expansion_mode else "revival"
        ranked_df = cached_rank_placement(mode_key=mode_key, w_u=float(w_u), w_p=float(w_p))

        active_ids = [int(s) for s in cfg["decision_engine"]["placement"]["active_reference_sensor_ids"]]
        active_map = stations_audit.loc[stations_audit["sensor_id"].astype(int).isin(active_ids)].drop_duplicates(
            "sensor_id"
        )

        fig_plan = go.Figure()
        fig_plan.add_trace(
            go.Scattermap(
                lat=active_map["lat"],
                lon=active_map["lon"],
                mode="markers",
                marker={"size": 13, "color": COLOR_REF},
                name=f"Trạm chuẩn đang chạy ({len(active_map)} trạm)",
                text=[
                    f"<b>{html.escape(str(r['name']))}</b><br>Trạm chuẩn neo hiện hữu"
                    for _, r in active_map.iterrows()
                ],
                hoverinfo="text",
            )
        )
        all_lats = active_map["lat"].astype(float).tolist()
        all_lons = active_map["lon"].astype(float).tolist()
        if not ranked_df.empty:
            all_lats.extend(ranked_df["lat"].astype(float).tolist())
            all_lons.extend(ranked_df["lon"].astype(float).tolist())
            active_coords = list(
                zip(active_map["lat"].astype(float), active_map["lon"].astype(float), strict=True)
            )
            grouped_pts: dict[str, list[tuple[Any, str]]] = {}
            for _, r in ranked_df.iterrows():
                c_lat = float(r["lat"])
                c_lon = float(r["lon"])
                anchor_to_east = any(
                    (a_lon > c_lon) and (a_lon - c_lon < 0.06) and (abs(a_lat - c_lat) < 0.025)
                    for a_lat, a_lon in active_coords
                )
                # Shift label left when an active reference marker sits immediately east or near eastern edge.
                if anchor_to_east or c_lon > max(all_lons) - 0.01:
                    pos = "middle left"
                    label_txt = f"#{int(r['rank'])} {r['name']}  "
                elif c_lat > max(all_lats) - 0.01:
                    pos = "bottom center"
                    label_txt = f"#{int(r['rank'])} {r['name']}"
                else:
                    pos = "middle right"
                    label_txt = f"  #{int(r['rank'])} {r['name']}"
                grouped_pts.setdefault(pos, []).append((r, label_txt))
            for idx_pos, (pos, items) in enumerate(grouped_pts.items()):
                fig_plan.add_trace(
                    go.Scattermap(
                        lat=[float(row["lat"]) for row, _ in items],
                        lon=[float(row["lon"]) for row, _ in items],
                        mode="markers+text",
                        marker={"size": 18, "color": COLOR_RAW},
                        text=[lbl for _, lbl in items],
                        textposition=pos,
                        textfont={"color": COLOR_REF, "size": 12, "family": FONT_FAMILY},
                        name="Top 5 Vị trí Đề xuất",
                        legendgroup="top5_candidates",
                        showlegend=(idx_pos == 0),
                        hovertext=[
                            f"<b>Hạng #{int(row['rank'])}: {html.escape(str(row['name']))}</b><br>Độ bất định TB: {float(row['mean_uncertainty_width']):.1f} µg/m³<br>Cách trạm chuẩn: {float(row['nearest_active_km']):.1f} km<br>Điểm ưu tiên: {float(row['priority_score']):.2f}"
                            for row, _ in items
                        ],
                        hoverinfo="text",
                    )
                )
        fig_plan = style_plotly_map(
            fig_plan,
            lats=all_lats,
            lons=all_lons,
            height=430,
            width_hint_px=760,
            padding_factor=1.55,
            fallback_lat=float(cfg["region"]["center_lat"]),
            fallback_lon=float(cfg["region"]["center_lon"]),
        )
        with col_map:
            st.plotly_chart(fig_plan, width="stretch")

        st.markdown("##### Danh sách Top 5 Vị trí Ưu tiên Triển khai")
        if ranked_df.empty:
            st.warning("Không có ứng viên phù hợp thỏa mãn ràng buộc khoảng cách hiện tại.")
        else:
            top5_clean = ranked_df.loc[
                :, ["rank", "name", "mean_uncertainty_width", "nearest_active_km", "priority_score"]
            ].copy()
            top5_clean["rank"] = top5_clean["rank"].map(lambda r: f"#{int(r)}")
            top5_clean.columns = [
                "Hạng",
                "Khu vực / Trạm đề xuất",
                "Độ bất định TB (µg/m³)",
                "Cách trạm chuẩn (km)",
                "Điểm ưu tiên",
            ]
            st.dataframe(
                top5_clean,
                width="stretch",
                hide_index=True,
                column_config={
                    "Độ bất định TB (µg/m³)": st.column_config.NumberColumn("Độ bất định TB (µg/m³)", format="%.1f"),
                    "Cách trạm chuẩn (km)": st.column_config.NumberColumn("Cách trạm chuẩn (km)", format="%.1f km"),
                    "Điểm ưu tiên": st.column_config.ProgressColumn(
                        "Điểm ưu tiên", min_value=0.0, max_value=1.0, format="%.2f"
                    ),
                },
            )

    with sub_roi:
        col_roi, col_duty = st.columns([1.15, 1.0])

        with col_roi:
            st.markdown("##### Máy tính Ngân sách Mạng lưới 3 Năm")
            s1, s2 = st.columns(2)
            n_target = s1.slider("Tổng số trạm mục tiêu:", min_value=10, max_value=50, value=25, step=1)
            n_anchors = s2.slider(
                "Số trạm chuẩn neo:",
                min_value=2,
                max_value=min(10, n_target),
                value=min(5, n_target),
                step=1,
            )
            roi = compute_network_roi(n_target_nodes=n_target, n_reference_anchors=n_anchors, config=cfg)

            rk1, rk2 = st.columns(2)
            with rk1:
                render_kpi_card(
                    "Chi phí Thuần Trạm Chuẩn",
                    f"${roi['all_reference_total_3yr_usd']:,.0f}",
                    f"${roi['reference_cost_per_node_3yr_usd']:,.0f} / trạm (3 năm)",
                    "neutral",
                )
                render_kpi_card(
                    "Tiết kiệm Ngân sách",
                    f"${roi['savings_usd']:,.0f}",
                    f"Hiệu suất gấp {roi['cost_efficiency_multiplier']:.2f}x",
                    "positive",
                )
            with rk2:
                render_kpi_card(
                    "Chi phí Mạng Lai AI",
                    f"${roi['hybrid_total_3yr_usd']:,.0f}",
                    f"Giảm {roi['savings_pct']:.1f}% tổng chi phí",
                    "positive",
                )
                render_kpi_card(
                    "Quy mô cùng Ngân sách",
                    f"{roi['nodes_deployable_same_budget']} trạm",
                    f"So với {n_target} trạm thuần chuẩn",
                    "positive",
                )

            fig_roi = go.Figure(
                data=[
                    go.Bar(
                        name="CAPEX Ban đầu",
                        x=["Thuần Trạm Chuẩn", "Mạng Lai AI"],
                        y=[roi["all_reference_capex_usd"], roi["hybrid_capex_usd"]],
                        marker_color=COLOR_REF,
                    ),
                    go.Bar(
                        name="OPEX 3 Năm + AI",
                        x=["Thuần Trạm Chuẩn", "Mạng Lai AI"],
                        y=[roi["all_reference_opex_3yr_usd"], roi["hybrid_opex_3yr_usd"]],
                        marker_color=COLOR_CQR,
                    ),
                ]
            )
            fig_roi = style_plotly_figure(
                fig_roi,
                height=300,
                yaxis_title="Tổng Chi phí 3 Năm (USD)",
                title="So sánh Cơ cấu Vốn Đầu tư & Vận hành",
            )
            fig_roi.update_layout(barmode="stack", hovermode="x unified")
            fig_roi.update_yaxes(tickprefix="$", separatethousands=True)
            st.plotly_chart(fig_roi, width="stretch")

        with col_duty:
            st.markdown("##### Bảo trì Dự đoán Mùa Nồm (Adaptive Duty-Cycling)")
            d_sum = duty_sim["dragon_summary"]
            c_sum = duty_sim["cohort_summary"]
            dc_cfg = cfg["decision_engine"]["duty_cycling"]
            reduced_pct_label = round(float(dc_cfg["reduced_duty_ratio"]) * 100)
            dc_high_rh = float(dc_cfg["high_rh_threshold"])
            dc_low_dew = float(dc_cfg["low_dew_depression_c"])
            dc_safety_pm = float(dc_cfg["high_pm25_safety_override"])

            dk1, dk2 = st.columns(2)
            with dk1:
                render_kpi_card(
                    "Giờ giảm Tần suất Đo",
                    f"{d_sum['reduced_duty_pct']:.1f}%",
                    f"Toàn cụm đạt {c_sum['reduced_duty_pct']:.1f}%",
                    "positive",
                )
                render_kpi_card(
                    "Tuổi thọ Laser Kéo dài",
                    f"+{d_sum['lifespan_extension_months']:.1f} tháng",
                    f"{float(d_sum['baseline_lifespan_months']):.1f} → {float(d_sum['extended_lifespan_months']):.1f} tháng",
                    "positive",
                )
            with dk2:
                render_kpi_card(
                    "Giảm giờ Laser Mùa Nồm",
                    f"{d_sum['humid_laser_hours_saved_pct']:.1f}%",
                    f"Toàn cụm giảm {c_sum['humid_laser_hours_saved_pct']:.1f}%",
                    "positive",
                )
                render_kpi_card(
                    "An toàn Đỉnh Ô nhiễm",
                    f"{d_sum['high_pm25_full_duty_pct']:.1f}%",
                    f"100% đo tối đa khi PM2.5 thô ≥ {dc_safety_pm:.0f}",
                    "positive",
                )

            st.markdown(
                f"""
                <div class="exec-callout" style="margin-top: 6px;">
                    <strong>Cơ chế Bảo vệ Cảm biến Thông minh:</strong>
                    <ul style="margin: 6px 0 0 18px; padding: 0;">
                        <li>Tự động hạ chu kỳ chiếu laser xuống <b>{reduced_pct_label}%</b> khi độ ẩm ≥ {dc_high_rh:.0f}%, điểm sương sát nhiệt độ không khí (≤ {dc_low_dew:.1f}°C) và nồng độ 3 giờ qua ổn định.</li>
                        <li>Lập tức mở lại <b>100% công suất đo</b> nếu giá trị đo thô (<code>pm25_raw</code>) vượt ngưỡng cảnh báo {dc_safety_pm:.0f} µg/m³ — không bỏ sót bất kỳ đỉnh ô nhiễm nào.</li>
                        <li>Giảm bám ẩm &amp; suy hao đi-ốt quang học, kéo dài vòng đời cảm biến thêm <b>+{float(d_sum['lifespan_extension_months']):.1f} tháng</b>.</li>
                    </ul>
                </div>
                """,
                unsafe_allow_html=True,
            )
