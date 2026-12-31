"""Screen 5: Isolated Stress Lab (Real Random Benchmark, Fault Injection, Blackout, API/Latency)."""

import secrets
from typing import Any, Literal

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from src.stress_engine import (
    evaluate_track_a_window,
    inject_controlled_fault,
    run_scale_latency_benchmark,
    simulate_degraded_api_mode,
    simulate_station_blackout,
)
from src.ui_helpers import COLOR_RAW, COLOR_REF, render_kpi_card, style_plotly_figure


def _render_stress_random_benchmark(artifacts: dict[str, Any]) -> None:
    """Stress Lab Mode 1: Real-data random window benchmark & Track B LOSO summary."""
    cfg = artifacts["config"]
    preds_a = artifacts["preds_a"]
    report = artifacts["benchmark_report"]
    high_rh_threshold = float(cfg["quality_control"]["high_humidity_threshold"])

    wf_preds = preds_a.loc[preds_a["split_type"] == "walk_forward"].sort_values("timestamp_utc")
    min_d = wf_preds["timestamp_utc"].min().date()
    max_d = wf_preds["timestamp_utc"].max().date()
    max_start_d = max(min_d, (pd.Timestamp(max_d) - pd.Timedelta(days=14)).date())

    default_start = max(min_d, min(max_d, pd.Timestamp("2026-02-15").date()))
    default_end = min(max_d, max(default_start, pd.Timestamp("2026-03-01").date()))
    if "lab_last_valid_dates" not in st.session_state:
        st.session_state["lab_last_valid_dates"] = (default_start, default_end)
    if "lab_date_picker" not in st.session_state:
        st.session_state["lab_date_picker"] = (default_start, default_end)

    b_col1, b_col2 = st.columns([1.0, 1.8])
    if b_col1.button("Chọn ngẫu nhiên 14 ngày", key="btn_random_window", width="stretch"):
        span_days = max(0, (max_start_d - min_d).days)
        rand_offset = secrets.randbelow(span_days + 1)
        r_start = (pd.Timestamp(min_d) + pd.Timedelta(days=rand_offset)).date()
        r_end = min(max_d, (pd.Timestamp(r_start) + pd.Timedelta(days=14)).date())
        st.session_state["lab_date_picker"] = (r_start, r_end)
        st.session_state["lab_last_valid_dates"] = (r_start, r_end)

    picked_lab = b_col2.date_input(
        "Khoảng ngày kiểm định thực tế:",
        min_value=min_d,
        max_value=max_d,
        key="lab_date_picker",
    )
    if isinstance(picked_lab, tuple) and len(picked_lab) == 2:
        lab_start, lab_end = (
            (picked_lab[0], picked_lab[1])
            if picked_lab[0] <= picked_lab[1]
            else (picked_lab[1], picked_lab[0])
        )
        st.session_state["lab_last_valid_dates"] = (lab_start, lab_end)
    else:
        lab_start, lab_end = st.session_state["lab_last_valid_dates"]

    lab_win = evaluate_track_a_window(
        wf_preds,
        start_utc=f"{lab_start}T00:00:00Z",
        end_utc=f"{lab_end}T23:59:59Z",
        high_rh_threshold=high_rh_threshold,
    )

    model_vi = {
        "raw_sensor": "Cảm biến Thô (Raw)",
        "ridge": "Hồi quy Tuyến tính (Ridge)",
        "conformal_lgbm": "AI Hiệu chuẩn (Conformal LightGBM)",
    }
    bench_rows = []
    for slice_lbl, bundle in [("Toàn khung giờ", lab_win["full"]), ("Giờ Nồm ẩm (RH ≥ 85%)", lab_win["high_rh"])]:
        for model_key in ("raw_sensor", "ridge", "conformal_lgbm"):
            m = bundle[model_key]
            bench_rows.append(
                {
                    "Phạm vi đánh giá": slice_lbl,
                    "Mô hình": model_vi[model_key],
                    "Số giờ": m["n_samples"],
                    "MAE (µg/m³)": m["mae"],
                    "RMSE (µg/m³)": m["rmse"],
                    "R²": m["r2"],
                    "Thiên lệch": m["bias"],
                    "Độ phủ (%)": m["coverage_pct"],
                }
            )
    bench_df = pd.DataFrame(bench_rows)

    cqr_mae_win = lab_win["full"]["conformal_lgbm"]["mae"]
    raw_mae_win = lab_win["full"]["raw_sensor"]["mae"]
    win_pass = cqr_mae_win is not None and raw_mae_win is not None and cqr_mae_win < raw_mae_win
    pill_html = (
        '<span class="exec-pill-ok">ĐẠT: AI vượt Cảm biến thô</span>'
        if win_pass
        else '<span class="exec-pill-warn">CẦN KIỂM TRA</span>'
    )
    st.markdown(
        f"**Kết quả Khung {lab_start} → {lab_end}** ({lab_win['n_samples']} giờ dữ liệu thật) &nbsp; {pill_html}",
        unsafe_allow_html=True,
    )
    st.dataframe(
        bench_df,
        width="stretch",
        hide_index=True,
        column_config={
            "MAE (µg/m³)": st.column_config.NumberColumn("MAE (µg/m³)", format="%.2f"),
            "RMSE (µg/m³)": st.column_config.NumberColumn("RMSE (µg/m³)", format="%.2f"),
            "R²": st.column_config.NumberColumn("R²", format="%.2f"),
            "Thiên lệch": st.column_config.NumberColumn("Thiên lệch", format="%+.2f"),
            "Độ phủ (%)": st.column_config.NumberColumn("Độ phủ (%)", format="%.1f%%"),
        },
    )

    n_loso_stations = int(report["track_b"].get("n_stations", 16))
    with st.expander(f"Xem chi tiết Kiểm định Không gian {n_loso_stations} Trạm (Track B LOSO-CV)"):
        loso_vi = {
            "cams_raw": "Vệ tinh CAMS Thô",
            "spatial_idw": "Nội suy Khoảng cách (IDW)",
            "ridge": "Hồi quy Tuyến tính (Ridge)",
            "conformal_lgbm": "AI Hiệu chuẩn Phần dư (CQR)",
        }
        loso_rows = [
            {
                "Mô hình": loso_vi.get(k, k),
                "Số mẫu": v["n_samples"],
                "MAE (µg/m³)": v["mae"],
                "RMSE (µg/m³)": v["rmse"],
                "R²": v["r2"],
                "Độ phủ (%)": v["coverage_pct"],
            }
            for k, v in report["track_b"]["loso_full"].items()
        ]
        st.dataframe(
            pd.DataFrame(loso_rows),
            width="stretch",
            hide_index=True,
            column_config={
                "MAE (µg/m³)": st.column_config.NumberColumn("MAE (µg/m³)", format="%.2f"),
                "RMSE (µg/m³)": st.column_config.NumberColumn("RMSE (µg/m³)", format="%.2f"),
                "R²": st.column_config.NumberColumn("R²", format="%.2f"),
                "Độ phủ (%)": st.column_config.NumberColumn("Độ phủ (%)", format="%.1f%%"),
            },
        )
        per_st_df = pd.DataFrame(report["track_b"]["per_station_loso"]).loc[
            :, ["station_name", "n_samples", "cams_mae", "idw_mae", "cqr_mae", "cqr_r2", "cqr_coverage_pct"]
        ].copy()
        per_st_df["station_name"] = per_st_df["station_name"].astype(str).str.strip()
        per_st_df.columns = [
            "Tên trạm bị ẩn (LOSO)",
            "Số giờ",
            "MAE CAMS",
            "MAE IDW",
            "MAE AI (CQR)",
            "R² AI",
            "Độ phủ (%)",
        ]
        st.dataframe(
            per_st_df,
            width="stretch",
            hide_index=True,
            column_config={
                "MAE CAMS": st.column_config.NumberColumn("MAE CAMS", format="%.2f"),
                "MAE IDW": st.column_config.NumberColumn("MAE IDW", format="%.2f"),
                "MAE AI (CQR)": st.column_config.NumberColumn("MAE AI (CQR)", format="%.2f"),
                "R² AI": st.column_config.NumberColumn("R² AI", format="%.2f"),
                "Độ phủ (%)": st.column_config.NumberColumn("Độ phủ (%)", format="%.1f%%"),
            },
        )


def _render_stress_fault_injection(artifacts: dict[str, Any]) -> None:
    """Stress Lab Mode 2: Controlled in-memory fault injection."""
    cfg = artifacts["config"]
    gold_df = artifacts["gold_df"]
    drift_min_hours = int(cfg["fault_diagnosis"]["drift_min_valid_hours"])
    target_sid = int(cfg["calibration"]["target_sensor_id"])

    fault_label_map: dict[str, Literal["FLATLINE", "SPIKE", "DRIFT"]] = {
        "Đứng hình / Kẹt giá trị (Flatline)": "FLATLINE",
        "Nhảy vọt bất thường (Spike)": "SPIKE",
        "Trôi nền kéo dài (Drift)": "DRIFT",
    }
    f1, f2, f3 = st.columns(3)
    fault_label = f1.selectbox("Loại lỗi mô phỏng:", options=list(fault_label_map.keys()))
    fault_type = fault_label_map[fault_label]

    fault_duration = f2.slider(
        "Thời lượng tiêm (giờ):",
        min_value=1,
        max_value=168,
        value=12 if fault_type == "FLATLINE" else (2 if fault_type == "SPIKE" else 140),
        key=f"fault_dur_{fault_type}",
    )
    fault_mag = f3.number_input(
        "Biên độ / Giá trị tiêm (µg/m³):",
        min_value=0.0,
        max_value=900.0,
        value=45.0 if fault_type == "FLATLINE" else (400.0 if fault_type == "SPIKE" else 65.0),
        key=f"fault_mag_{fault_type}",
    )
    if fault_type == "DRIFT" and fault_duration < drift_min_hours:
        st.caption(
            f"Lưu ý: Bộ chẩn đoán trôi nền yêu cầu tối thiểu **{drift_min_hours} giờ** hợp lệ trong cửa sổ 14 ngày; "
            "thời lượng ngắn hơn có thể chưa kích hoạt cờ `SUSPECT_DRIFT`."
        )

    if st.button("Chạy Tiêm Lỗi & Kiểm tra Engine", key="btn_fault_inj"):
        cohort_act = gold_df.loc[gold_df["cohort"] == str(cfg["calibration"]["target_cohort"])].copy()
        max_t = cohort_act["timestamp_utc"].max()
        recent_cohort = cohort_act.loc[cohort_act["timestamp_utc"] > max_t - pd.Timedelta(days=14)].copy()
        dragon_len = len(recent_cohort.loc[recent_cohort["sensor_id"] == target_sid])
        safe_start = min(24, max(0, dragon_len - fault_duration - 1))

        st.session_state["last_inj_res"] = inject_controlled_fault(
            recent_cohort,
            fault_type=fault_type,
            start_idx=safe_start,
            duration_hours=fault_duration,
            magnitude=fault_mag,
            config=cfg,
            target_sensor_id=target_sid,
        )

    inj_res = st.session_state.get("last_inj_res")
    if inj_res is not None:
        is_ok = inj_res["detected_hours_count"] > 0
        c1, c2, c3 = st.columns(3)
        with c1:
            render_kpi_card(
                "Kết quả Kiểm thử Engine",
                "ĐẠT" if is_ok else "CHƯA BẮT ĐƯỢC",
                f"Kịch bản: {inj_res['fault_type']}",
                "positive" if is_ok else "warning",
            )
        with c2:
            render_kpi_card(
                "Số giờ Bắt trúng",
                f"{inj_res['detected_hours_count']} / {inj_res['injected_hours']} giờ",
                "Không trộn vào dữ liệu thật",
                "positive" if is_ok else "neutral",
            )
        with c3:
            offset_val = inj_res["first_detected_offset_hours"]
            render_kpi_card(
                "Độ trễ Phát hiện",
                f"{offset_val} giờ" if offset_val is not None else "N/A",
                "Tính từ lúc sự cố xảy ra",
                "neutral",
            )

        sim_dragon = inj_res["simulated_df"].loc[
            inj_res["simulated_df"]["sensor_id"] == target_sid
        ].sort_values("timestamp_utc")
        det_pts = sim_dragon.loc[sim_dragon["sensor_status"] == inj_res["expected_status"]]

        fig_inj = go.Figure()
        fig_inj.add_trace(
            go.Scatter(
                x=sim_dragon["timestamp_utc"],
                y=sim_dragon["pm25_raw"],
                mode="lines",
                connectgaps=False,
                name="PM2.5 sau tiêm lỗi",
                line={"color": COLOR_REF, "width": 1.7},
            )
        )
        fig_inj.add_trace(
            go.Scatter(
                x=det_pts["timestamp_utc"],
                y=det_pts["pm25_raw"],
                mode="markers",
                name="Engine tự động gắn cờ lỗi",
                marker={"color": COLOR_RAW, "size": 9, "symbol": "diamond"},
            )
        )
        fig_inj = style_plotly_figure(
            fig_inj,
            height=340,
            xaxis_title="Thời gian (UTC)",
            yaxis_title="PM2.5 (µg/m³)",
            title=f"Diễn biến Tiêm lỗi & Điểm Bắt trúng — {inj_res['fault_type']}",
        )
        fig_inj.update_layout(hovermode="x unified")
        st.plotly_chart(fig_inj, width="stretch")


def _render_stress_blackout(artifacts: dict[str, Any], models: dict[str, Any]) -> None:
    """Stress Lab Mode 3: Simulate live station blackout and revival ranking response."""
    cfg = artifacts["config"]
    gold_df = artifacts["gold_df"]
    stations_audit = artifacts["stations_audit"]
    track_b_model = models["track_b"]

    name_lookup = dict(
        zip(
            stations_audit["sensor_id"].astype(int),
            stations_audit["name"].astype(str).str.strip(),
            strict=True,
        )
    )
    active_refs = [int(s) for s in cfg["decision_engine"]["placement"]["active_reference_sensor_ids"]]
    blk_sid = st.selectbox(
        "Chọn trạm chuẩn mô phỏng mất kết nối đột ngột:",
        options=active_refs,
        index=min(1, len(active_refs) - 1),
        format_func=lambda sid: f"{name_lookup.get(sid, f'Trạm {sid}')} (ID: {sid})",
    )

    if st.button("Mô phỏng Tắt trạm (7 ngày gần nhất)", key="btn_blackout"):
        st.session_state["last_blk_res"] = simulate_station_blackout(
            gold_df, blk_sid, track_b_model, cfg, days=7
        )

    blk_res = st.session_state.get("last_blk_res")
    if blk_res is not None:
        rank_val = blk_res["revival_rank_after_blackout"]
        rank_label = f"#{rank_val}" if rank_val is not None else "Ngoài top"
        c1, c2, c3 = st.columns(3)
        with c1:
            render_kpi_card(
                f"Độ bất định khi tắt {blk_res['station_name']}",
                f"{blk_res['blackout_mean_width_ugm3']:.2f} µg/m³",
                "Trung bình dải tin cậy [q10–q90] khu vực",
                "warning",
            )
        with c2:
            render_kpi_card(
                "Trạm chuẩn gần nhất còn lại",
                f"{blk_res['nearest_remaining_ref_km']:.2f} km",
                "Khoảng cách nội suy thay thế",
                "neutral",
            )
        with c3:
            render_kpi_card(
                "Hạng ưu tiên Khôi phục",
                rank_label,
                "Đề xuất bởi bộ tối ưu vị trí",
                "positive" if rank_val is not None else "neutral",
            )


def _render_stress_api_latency(artifacts: dict[str, Any], models: dict[str, Any]) -> None:
    """Stress Lab Mode 4: API outage fallback safety & 4,800-row batch latency benchmark."""
    cfg = artifacts["config"]
    gold_df = artifacts["gold_df"]
    track_a_model = models["track_a"]
    track_b_model = models["track_b"]
    target_sid = int(cfg["calibration"]["target_sensor_id"])

    col_deg, col_lat = st.columns(2)
    with col_deg:
        st.markdown("##### 1. Kiểm thử Đứt API Thời tiết / Vệ tinh")
        outage_map: dict[str, Literal["weather_outage", "cams_outage", "both_outage"]] = {
            "Mất API Thời tiết (Open-Meteo)": "weather_outage",
            "Mất API Vệ tinh (CAMS)": "cams_outage",
            "Mất đồng thời cả 2 API": "both_outage",
        }
        outage_lbl = st.selectbox("Kịch bản mất dữ liệu:", options=list(outage_map.keys()))
        if st.button("Kiểm tra Chế độ Suy giảm An toàn", key="btn_degraded"):
            sample_row = gold_df.loc[gold_df["sensor_id"] == target_sid].tail(12)
            st.session_state["last_deg_res"] = simulate_degraded_api_mode(
                sample_row, track_a_model, missing_mode=outage_map[outage_lbl], config=cfg
            )
        deg_res = st.session_state.get("last_deg_res")
        if deg_res is not None:
            render_kpi_card(
                "Trạng thái Suy giảm An toàn",
                "VẬN HÀNH AN TOÀN" if not deg_res["crashed"] else "LỖI",
                f"Biên tin cậy tự nới rộng: {deg_res['normal_mean_width']} → {deg_res['degraded_mean_width']} µg/m³ · Không dùng dữ liệu giả",
                "positive" if not deg_res["crashed"] else "negative",
            )

    with col_lat:
        st.markdown("##### 2. Đo Tốc độ Xử lý Lô 4.800 Dòng")
        st.caption("Mô phỏng suy luận đồng thời 200 trạm × 24 giờ (< 200 ms đạt chuẩn thực chiến).")
        if st.button("Đo Tốc độ 4.800 dòng", key="btn_latency"):
            st.session_state["last_lat_res"] = run_scale_latency_benchmark(
                track_a_model, track_b_model, gold_df, n_rows=4800
            )
        lat_res = st.session_state.get("last_lat_res")
        if lat_res is not None:
            pass_a = lat_res["track_a_latency_ms"] < 200.0
            pass_b = lat_res["track_b_latency_ms"] < 200.0
            l1, l2 = st.columns(2)
            with l1:
                render_kpi_card(
                    "Tốc độ Nhánh A",
                    f"{lat_res['track_a_latency_ms']} ms",
                    "ĐẠT (< 200 ms)" if pass_a else "CHẬM",
                    "positive" if pass_a else "warning",
                )
            with l2:
                render_kpi_card(
                    "Tốc độ Nhánh B",
                    f"{lat_res['track_b_latency_ms']} ms",
                    "ĐẠT (< 200 ms)" if pass_b else "CHẬM",
                    "positive" if pass_b else "warning",
                )


def render_screen_stress_lab(artifacts: dict[str, Any], models: dict[str, Any]) -> None:
    """Render focused Stress Lab with 1 test at a time via segmented control."""
    st.subheader("Phòng Thử nghiệm & Kiểm tải (Stress Lab)")
    st.caption(
        "Kiểm định độ chính xác trên dữ liệu thực địa ngẫu nhiên và mô phỏng sự cố cách ly hoàn toàn khỏi dữ liệu sản xuất."
    )

    st.markdown(
        '<div class="exec-banner-real"><strong>Tách bạch Dữ liệu Nghiêm ngặt:</strong> Bài test Benchmark dùng 100% Dữ liệu Thật. Các bài mô phỏng sự cố chỉ chạy trên bản sao trong bộ nhớ, tuyệt đối không ghi đè dữ liệu Gold.</div>',
        unsafe_allow_html=True,
    )

    lab_options = [
        "Benchmark Ngẫu nhiên (Thật)",
        "Tiêm Lỗi Cảm biến",
        "Tắt Trạm Đột Ngột",
        "Đứt API & Đo Tốc độ",
    ]
    selected_mode = st.segmented_control(
        "Chọn bài kiểm thử:",
        options=lab_options,
        default=lab_options[0],
        required=True,
        key="stress_lab_mode",
        label_visibility="collapsed",
        width="stretch",
    )
    active_mode = selected_mode or lab_options[0]

    if active_mode == lab_options[0]:
        _render_stress_random_benchmark(artifacts)
    elif active_mode == lab_options[1]:
        _render_stress_fault_injection(artifacts)
    elif active_mode == lab_options[2]:
        _render_stress_blackout(artifacts, models)
    else:
        _render_stress_api_latency(artifacts, models)
