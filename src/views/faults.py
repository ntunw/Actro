"""Screen 3: 5-State Sensor Fault Diagnosis & Health Audit."""

from typing import Any

import plotly.graph_objects as go
import streamlit as st

from src.schemas import SensorStatus
from src.ui_data import STATION_TYPE_VI
from src.ui_helpers import (
    COLOR_REF,
    SENSOR_STATUS_META,
    render_kpi_card,
    resample_for_display,
    style_plotly_figure,
)


def render_screen_fault_diagnosis(artifacts: dict[str, Any]) -> None:
    """Render 5-state fault diagnosis audit table and per-station timeline."""
    fault_summary = artifacts["fault_summary"]
    gold_df = artifacts["gold_df"]

    st.subheader("Chẩn đoán Lỗi Cảm biến 5 Cấp độ")
    st.caption(
        "Phân loại nhân quả trực tuyến: Khỏe mạnh · Trôi nền kéo dài · Đứng hình (kẹt giá trị) · Nhảy vọt bất thường · Mất tín hiệu."
    )

    cohort_map = {
        "Cụm Hoạt động 2025–2026": "cohort_active_2025_2026",
        "Cụm Lịch sử 2024–2025": "cohort_dense_2024_2025",
        "Toàn bộ 2 giai đoạn": "ALL",
    }

    f_col1, f_col2, f_col3 = st.columns([1.2, 2.0, 1.3])
    cohort_label = f_col1.selectbox("Giai đoạn mạng lưới:", options=list(cohort_map.keys()), index=0)
    cohort_key = cohort_map[cohort_label]

    filtered_summary = (
        fault_summary
        if cohort_key == "ALL"
        else fault_summary.loc[fault_summary["cohort"] == cohort_key]
    ).copy()

    station_source = gold_df if cohort_key == "ALL" else gold_df.loc[gold_df["cohort"] == cohort_key]
    station_choices = sorted(
        station_source[["cohort", "sensor_id", "station_name"]].drop_duplicates().to_dict(orient="records"),
        key=lambda r: (r["cohort"], str(r["station_name"]).strip()),
    )
    default_idx = next(
        (i for i, r in enumerate(station_choices) if int(r["sensor_id"]) == 7772087),
        0,
    )
    picked_station = f_col2.selectbox(
        "Chọn trạm cần soi chuỗi lỗi:",
        options=station_choices,
        index=default_idx,
        format_func=lambda r: f"{str(r['station_name']).strip()} (ID: {int(r['sensor_id'])})",
    )
    res_mode = f_col3.radio(
        "Độ phân giải nền:",
        options=["Tự động làm mượt (6h/ngày)", "Chi tiết từng giờ"],
        index=0,
        horizontal=True,
    )

    st_stats = fault_summary.loc[
        (fault_summary["cohort"] == picked_station["cohort"])
        & (fault_summary["sensor_id"] == int(picked_station["sensor_id"]))
    ]
    if not st_stats.empty:
        row_s = st_stats.iloc[0]
        hard_faults = int(row_s["fault_flatline_count"]) + int(row_s["fault_spike_count"])
        c1, c2, c3, c4 = st.columns(4)
        with c1:
            render_kpi_card(
                "Độ đầy đủ dữ liệu",
                f"{float(row_s['completeness_pct']):.1f}%",
                f"{int(row_s['valid_rows']):,} giờ hợp lệ",
                "neutral",
            )
        with c2:
            drift_hrs = int(row_s["suspect_drift_count"])
            render_kpi_card(
                "Tỷ lệ giờ Khỏe mạnh",
                f"{float(row_s['healthy_pct']):.1f}%",
                f"Trôi nền: {drift_hrs:,} giờ",
                "warning" if drift_hrs > 0 else "positive",
            )
        with c3:
            render_kpi_card(
                "Lỗi cứng (Đứng hình / Nhảy vọt)",
                f"{hard_faults} giờ",
                f"Đứng hình {int(row_s['fault_flatline_count'])}h · Nhảy vọt {int(row_s['fault_spike_count'])}h",
                "negative" if hard_faults > 0 else "positive",
            )
        with c4:
            h_score = float(row_s["health_score"])
            render_kpi_card(
                "Điểm Sức khỏe Trạm",
                f"{h_score:.1f} / 100",
                "Trọng số đầy đủ & độ sạch",
                "positive" if h_score >= 70 else "warning",
            )

    st_df = gold_df.loc[
        (gold_df["cohort"] == picked_station["cohort"])
        & (gold_df["sensor_id"] == int(picked_station["sensor_id"]))
    ].sort_values("timestamp_utc")

    bg_df, bg_label, _ = resample_for_display(st_df, res_mode, ["pm25_raw", "ref_idw_pm25"])

    fig_fault = go.Figure()
    if "ref_idw_pm25" in bg_df.columns:
        fig_fault.add_trace(
            go.Scatter(
                x=bg_df["timestamp_utc"],
                y=bg_df["ref_idw_pm25"],
                mode="lines",
                connectgaps=False,
                line={"color": COLOR_REF, "width": 1.4},
                opacity=0.5,
                name="Mặt bằng cụm chuẩn lân cận",
            )
        )
    fig_fault.add_trace(
        go.Scatter(
            x=bg_df["timestamp_utc"],
            y=bg_df["pm25_raw"],
            mode="lines",
            connectgaps=False,
            line={"color": "#475569", "width": 1.6},
            name=f"PM2.5 đo tại trạm ({bg_label})",
        )
    )

    for status_val in (
        SensorStatus.FAULT_SPIKE.value,
        SensorStatus.FAULT_FLATLINE.value,
        SensorStatus.SUSPECT_DRIFT.value,
    ):
        meta = SENSOR_STATUS_META[status_val]
        f_sub = st_df.loc[st_df["sensor_status"] == status_val]
        if not f_sub.empty:
            fig_fault.add_trace(
                go.Scatter(
                    x=f_sub["timestamp_utc"],
                    y=f_sub["pm25_raw"],
                    mode="markers",
                    marker={
                        "color": meta["color"],
                        "size": meta["size"],
                        "symbol": meta["symbol"],
                    },
                    name=f"{meta['label_vi']} ({len(f_sub)}h)",
                )
            )

    fig_fault = style_plotly_figure(
        fig_fault,
        height=390,
        xaxis_title="Thời gian (UTC)",
        yaxis_title="PM2.5 (µg/m³)",
        title=f"Diễn biến Sức khỏe & Điểm Bắt lỗi — {str(picked_station['station_name']).strip()}",
    )
    fig_fault.update_layout(hovermode="x unified")
    st.plotly_chart(fig_fault, width="stretch")

    st.markdown("##### Bảng Kiểm toán Sức khỏe Toàn mạng")
    audit_display = filtered_summary.sort_values("health_score", ascending=False).copy()
    audit_display["hard_fault_hours"] = (
        audit_display["fault_flatline_count"] + audit_display["fault_spike_count"]
    )
    audit_display["type_vi"] = audit_display["station_type"].map(
        lambda t: STATION_TYPE_VI.get(str(t), str(t))
    )
    audit_table = audit_display.loc[
        :,
        [
            "station_name",
            "type_vi",
            "completeness_pct",
            "healthy_pct",
            "suspect_drift_count",
            "hard_fault_hours",
            "health_score",
        ],
    ]
    audit_table.columns = [
        "Tên trạm",
        "Loại",
        "Đầy đủ (%)",
        "Khỏe mạnh (%)",
        "Trôi nền (giờ)",
        "Đứng hình / Nhảy vọt (giờ)",
        "Điểm sức khỏe",
    ]
    st.dataframe(
        audit_table,
        width="stretch",
        hide_index=True,
        column_config={
            "Đầy đủ (%)": st.column_config.NumberColumn("Đầy đủ (%)", format="%.1f%%"),
            "Khỏe mạnh (%)": st.column_config.NumberColumn("Khỏe mạnh (%)", format="%.1f%%"),
            "Trôi nền (giờ)": st.column_config.NumberColumn("Trôi nền (giờ)", format="%d"),
            "Đứng hình / Nhảy vọt (giờ)": st.column_config.NumberColumn("Đứng hình / Nhảy vọt (giờ)", format="%d"),
            "Điểm sức khỏe": st.column_config.ProgressColumn(
                "Điểm sức khỏe", min_value=0, max_value=100, format="%.1f"
            ),
        },
    )
