"""Screen 2: Humid PM2.5 Calibration & Single-Hour TreeSHAP Inspector."""

from typing import Any, Literal

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from src.stress_engine import evaluate_track_a_window
from src.ui_data import cached_single_hour_shap
from src.ui_helpers import (
    COLOR_BAND,
    COLOR_CQR,
    COLOR_HUMID,
    COLOR_RAW,
    COLOR_REF,
    contiguous_high_rh_spans,
    render_kpi_card,
    resample_for_display,
    style_plotly_figure,
    translate_feature_name,
)


def render_screen_calibration(artifacts: dict[str, Any]) -> None:
    """Render Track A humid calibration performance and localized TreeSHAP inspector."""
    cfg = artifacts["config"]
    preds_a = artifacts["preds_a"]
    gold_df = artifacts["gold_df"]
    high_rh_threshold = float(cfg["quality_control"]["high_humidity_threshold"])
    target_sid = int(cfg["calibration"]["target_sensor_id"])
    target_cohort = str(cfg["calibration"]["target_cohort"])

    st.subheader("Hiệu chuẩn AI & Khử nhiễu Mùa Nồm")
    st.caption(
        f"Đánh giá mô hình Conformal Quantile Regression trên cảm biến giá rẻ Dragon (ID: {target_sid}) tại Hà Nội."
    )

    wf_df = preds_a.loc[preds_a["split_type"] == "walk_forward"]
    ho_df = preds_a.loc[preds_a["split_type"] == "holdout"]
    min_date = preds_a["timestamp_utc"].min().date()
    max_date = preds_a["timestamp_utc"].max().date()

    c_preset, c_res = st.columns([2.1, 1.4])
    preset = c_preset.selectbox(
        "Khung thời gian kiểm định:",
        options=[
            "Đỉnh Nồm 14 ngày (02/2026)",
            "Cả Mùa Nồm (02–03/2026)",
            "Kiểm định Độc lập (09–11/2026)",
            "Toàn bộ Walk-Forward 2026",
            "Tùy chọn khoảng ngày",
        ],
        index=0,
    )
    resolution_mode = c_res.radio(
        "Độ phân giải hiển thị:",
        options=["Tự động làm mượt (6h/ngày)", "Chi tiết từng giờ"],
        index=0,
        horizontal=True,
    )

    if preset == "Đỉnh Nồm 14 ngày (02/2026)":
        start_d, end_d = pd.Timestamp("2026-02-01").date(), pd.Timestamp("2026-02-15").date()
        source_preds = wf_df
    elif preset == "Cả Mùa Nồm (02–03/2026)":
        start_d, end_d = pd.Timestamp("2026-02-01").date(), pd.Timestamp("2026-03-31").date()
        source_preds = wf_df
    elif preset == "Kiểm định Độc lập (09–11/2026)":
        start_d, end_d = ho_df["timestamp_utc"].min().date(), ho_df["timestamp_utc"].max().date()
        source_preds = ho_df
    elif preset == "Toàn bộ Walk-Forward 2026":
        start_d, end_d = wf_df["timestamp_utc"].min().date(), wf_df["timestamp_utc"].max().date()
        source_preds = wf_df
    else:
        picked = st.date_input(
            "Chọn khoảng ngày kiểm định (UTC):",
            value=(pd.Timestamp("2026-02-01").date(), pd.Timestamp("2026-02-15").date()),
            min_value=min_date,
            max_value=max_date,
        )
        if isinstance(picked, tuple) and len(picked) == 2:
            start_d, end_d = (picked[0], picked[1]) if picked[0] <= picked[1] else (picked[1], picked[0])
        else:
            start_d, end_d = min_date, max_date
        source_preds = preds_a

    win_res = evaluate_track_a_window(
        source_preds,
        start_utc=f"{start_d}T00:00:00Z",
        end_utc=f"{end_d}T23:59:59Z",
        high_rh_threshold=high_rh_threshold,
    )
    full_m = win_res["full"]
    rh_m = win_res["high_rh"]

    raw_mae = full_m["raw_sensor"]["mae"]
    cqr_mae = full_m["conformal_lgbm"]["mae"]
    mae_drop_pct = ((raw_mae - cqr_mae) / raw_mae * 100.0) if (raw_mae and cqr_mae is not None) else 0.0
    cqr_cov = full_m["conformal_lgbm"]["coverage_pct"]
    cqr_width = full_m["conformal_lgbm"]["mean_width"]
    raw_rh_bias = rh_m["raw_sensor"]["bias"]
    cqr_rh_bias = rh_m["conformal_lgbm"]["bias"]

    m1, m2, m3, m4 = st.columns(4)
    with m1:
        render_kpi_card(
            "Sai số Cảm biến Thô (MAE)",
            f"{raw_mae:.2f} µg/m³" if raw_mae is not None else "N/A",
            f"Lệch dương mùa nồm: {raw_rh_bias:+.1f} µg/m³" if raw_rh_bias is not None else "",
            "negative",
        )
    with m2:
        if raw_mae and cqr_mae is not None:
            mae_delta_text = (
                f"-{mae_drop_pct:.1f}% sai số"
                if mae_drop_pct >= 0
                else f"+{abs(mae_drop_pct):.1f}% sai số"
            )
            mae_delta_type: Literal["positive", "negative"] = (
                "positive" if mae_drop_pct >= 0 else "negative"
            )
        else:
            mae_delta_text = ""
            mae_delta_type = "positive"
        render_kpi_card(
            "Sai số AI Hiệu chuẩn (CQR)",
            f"{cqr_mae:.2f} µg/m³" if cqr_mae is not None else "N/A",
            mae_delta_text,
            mae_delta_type,
        )
    with m3:
        render_kpi_card(
            "Độ phủ Dải tin cậy (q10–q90)",
            f"{cqr_cov:.1f}%" if cqr_cov is not None else "N/A",
            f"Độ rộng TB: {cqr_width:.1f} µg/m³" if cqr_width is not None else "",
            "neutral",
        )
    with m4:
        render_kpi_card(
            "Thiên lệch AI Mùa Nồm",
            f"{cqr_rh_bias:+.2f} µg/m³" if cqr_rh_bias is not None else "N/A",
            f"Thô lệch tới {raw_rh_bias:+.1f} µg/m³" if raw_rh_bias is not None else "",
            "positive",
        )

    plot_df = win_res["filtered_df"]
    if plot_df.empty:
        st.warning("Không có dữ liệu kiểm định trong khung ngày đã chọn.")
        return

    plot_ready, res_label, step_hours = resample_for_display(
        plot_df,
        resolution_mode,
        ["y_true", "q50", "q10", "q90", "raw", "relative_humidity_2m"],
    )

    fig_ts = go.Figure()
    for t0, t1 in contiguous_high_rh_spans(plot_ready, high_rh_threshold, step_hours=step_hours):
        fig_ts.add_vrect(x0=t0, x1=t1, fillcolor=COLOR_HUMID, line_width=0, layer="below")

    fig_ts.add_trace(
        go.Scatter(
            x=plot_ready["timestamp_utc"],
            y=plot_ready["q90"],
            mode="lines",
            line={"width": 0},
            showlegend=False,
            hoverinfo="skip",
        )
    )
    fig_ts.add_trace(
        go.Scatter(
            x=plot_ready["timestamp_utc"],
            y=plot_ready["q10"],
            mode="lines",
            line={"width": 0},
            fill="tonexty",
            fillcolor=COLOR_BAND,
            name="Dải tin cậy AI (q10–q90)",
        )
    )
    fig_ts.add_trace(
        go.Scatter(
            x=plot_ready["timestamp_utc"],
            y=plot_ready["raw"],
            mode="lines",
            connectgaps=False,
            line={"color": COLOR_RAW, "width": 1.15, "dash": "dot"},
            opacity=0.72,
            name="Cảm biến thô (Dragon)",
        )
    )
    fig_ts.add_trace(
        go.Scatter(
            x=plot_ready["timestamp_utc"],
            y=plot_ready["y_true"],
            mode="lines",
            connectgaps=False,
            line={"color": COLOR_REF, "width": 2.1},
            name="Trạm chuẩn đối chứng",
        )
    )
    fig_ts.add_trace(
        go.Scatter(
            x=plot_ready["timestamp_utc"],
            y=plot_ready["q50"],
            mode="lines",
            connectgaps=False,
            line={"color": COLOR_CQR, "width": 2.3},
            name="AI Hiệu chuẩn (q50)",
        )
    )

    fig_ts = style_plotly_figure(
        fig_ts,
        height=400,
        xaxis_title="Thời gian (UTC)",
        yaxis_title="Nồng độ PM2.5 (µg/m³)",
        title=f"So sánh Chuỗi Thời gian PM2.5 ({res_label})",
    )
    fig_ts.update_layout(hovermode="x unified")
    st.plotly_chart(fig_ts, width="stretch")
    st.caption(
        f"Vùng nền xanh nhạt đánh dấu các khung giờ độ ẩm ≥ {high_rh_threshold:.0f}% (hạt ẩm gây cảm biến quang học báo vọt giả). "
        "KPI phía trên luôn tính trên dữ liệu 1 giờ gốc."
    )

    st.divider()
    st.markdown("### Giải thích Quyết định AI Từng giờ (TreeSHAP)")

    dragon_gold = gold_df.loc[
        (gold_df["sensor_id"] == target_sid)
        & (gold_df["cohort"] == target_cohort)
        & (gold_df["timestamp_utc"].isin(plot_df["timestamp_utc"]))
    ].sort_values("timestamp_utc")

    if dragon_gold.empty:
        st.info("Không tìm thấy dữ liệu Gold khớp cho giờ giải thích trong khung chọn.")
        return

    humid_rows = dragon_gold.loc[dragon_gold["relative_humidity_2m"] >= high_rh_threshold].copy()
    if not humid_rows.empty and "ref_idw_pm25" in humid_rows.columns:
        humid_rows["abs_raw_err"] = (humid_rows["pm25_raw"] - humid_rows["ref_idw_pm25"]).abs()
        default_ts = humid_rows.sort_values("abs_raw_err", ascending=False).iloc[0]["timestamp_utc"]
    else:
        default_ts = dragon_gold.iloc[0]["timestamp_utc"]

    ts_options = dragon_gold["timestamp_utc"].tolist()
    default_idx = ts_options.index(default_ts) if default_ts in ts_options else 0

    col_info, col_shap = st.columns([1.0, 1.8])
    with col_info:
        selected_ts = st.selectbox(
            "Chọn mốc giờ phân tích (UTC):",
            options=ts_options,
            index=default_idx,
            format_func=lambda t: t.strftime("%d/%m/%Y %H:%M UTC"),
        )
        row_gold = dragon_gold.loc[dragon_gold["timestamp_utc"] == selected_ts].iloc[[0]]
        shap_res = cached_single_hour_shap(selected_ts.isoformat(), "config.yaml")

        raw_val = float(row_gold["pm25_raw"].iloc[0])
        ref_val = (
            float(row_gold["ref_idw_pm25"].iloc[0])
            if ("ref_idw_pm25" in row_gold.columns and pd.notna(row_gold["ref_idw_pm25"].iloc[0]))
            else None
        )
        rh_val = float(row_gold["relative_humidity_2m"].iloc[0])

        render_kpi_card(
            "Cảm biến Thô lúc đo",
            f"{raw_val:.1f} µg/m³",
            f"Độ ẩm môi trường: {rh_val:.0f}%",
            "negative" if rh_val >= high_rh_threshold else "neutral",
        )
        render_kpi_card(
            "AI Hiệu chuẩn (q50)",
            f"{shap_res['q50']:.1f} µg/m³",
            f"Khoảng tin cậy: [{shap_res['q10']:.1f}, {shap_res['q90']:.1f}] µg/m³",
            "positive",
        )
        render_kpi_card(
            "Trạm chuẩn Đối chứng",
            f"{ref_val:.1f} µg/m³" if ref_val is not None else "N/A",
            f"Cụm Độ ẩm/Sương đóng góp: {shap_res['humidity_adjustment_ugm3']:+.1f} µg/m³",
            "neutral",
        )

    with col_shap:
        top_contrib = shap_res["contributions_df"].head(8).iloc[::-1]
        y_labels = [
            f"{translate_feature_name(str(r['feature']))} ({r['feature_value']:.1f})"
            if r["feature_value"] is not None
            else translate_feature_name(str(r["feature"]))
            for _, r in top_contrib.iterrows()
        ]
        bar_colors = [COLOR_CQR if v < 0 else COLOR_RAW for v in top_contrib["contribution_ugm3"]]

        fig_shap = go.Figure(
            go.Bar(
                x=top_contrib["contribution_ugm3"],
                y=y_labels,
                orientation="h",
                marker_color=bar_colors,
                text=[f"{v:+.1f}" for v in top_contrib["contribution_ugm3"]],
                textposition="outside",
                cliponaxis=False,
            )
        )
        fig_shap = style_plotly_figure(
            fig_shap,
            height=400,
            xaxis_title="Mức đóng góp vào dự báo PM2.5 (µg/m³)",
            yaxis_title="",
            title=f"8 Yếu tố Ảnh hưởng Lớn nhất (Nền: {shap_res['base_value']:.1f} → AI: {shap_res['q50']:.1f} µg/m³)",
            show_legend=False,
        )
        fig_shap.update_layout(margin={"l": 16, "r": 68, "t": 52, "b": 32})
        st.plotly_chart(fig_shap, width="stretch")
