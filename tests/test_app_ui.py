"""Streamlit AppTest end-to-end UI tests and localization/resampling helper tests."""

from pathlib import Path

import pandas as pd
from streamlit.testing.v1 import AppTest

from src import load_config
from src.ui_helpers import (
    resample_for_display,
    shorten_station_name,
    translate_feature_name,
)


def test_streamlit_app_renders_all_five_screens_and_interactions() -> None:
    """Verify app.py renders Top Bar navigation across all 5 screens, ROI sub-tabs, and Stress Lab cleanly."""
    app_path = Path(__file__).resolve().parents[1] / "app.py"
    at = AppTest.from_file(app_path, default_timeout=45)
    at.run()
    assert not at.exception, f"AppTest raised exception on initial load: {at.exception}"
    assert len(at.subheader) >= 1
    assert len(at.sidebar) == 0
    nav_ctrl = at.segmented_control(key="nav_screen")
    assert len(nav_ctrl.options) == 5

    for screen_name in (
        "Hiệu chuẩn AI",
        "Chẩn đoán Lỗi",
        "Quy hoạch & ROI",
    ):
        at.segmented_control(key="nav_screen").set_value(screen_name).run()
        assert not at.exception, f"AppTest raised exception on screen '{screen_name}': {at.exception}"

    assert len(at.tabs) == 2

    at.segmented_control(key="nav_screen").set_value("Stress Lab").run()
    assert not at.exception, f"AppTest raised exception entering Stress Lab: {at.exception}"

    at.button(key="btn_random_window").click().run()
    assert not at.exception, f"AppTest raised exception on btn_random_window: {at.exception}"

    at.date_input(key="lab_date_picker").set_value((pd.Timestamp("2026-02-15").date(),)).run()
    assert not at.exception, f"AppTest crashed on 1-tuple lab_date_picker: {at.exception}"

    mode_buttons = [
        ("Tiêm Lỗi Cảm biến", ("btn_fault_inj",)),
        ("Tắt Trạm Đột Ngột", ("btn_blackout",)),
        ("Đứt API & Đo Tốc độ", ("btn_degraded", "btn_latency")),
    ]
    for mode_label, btn_keys in mode_buttons:
        at.segmented_control(key="stress_lab_mode").set_value(mode_label).run()
        assert not at.exception, f"AppTest raised exception switching Stress Lab to '{mode_label}': {at.exception}"
        for btn_key in btn_keys:
            at.button(key=btn_key).click().run()
            assert not at.exception, f"AppTest raised exception clicking {btn_key}: {at.exception}"


def test_ui_helpers_localization_and_resampling() -> None:
    """Verify Vietnamese feature dictionary, station name shortening, and display smoothing >21 days."""
    assert shorten_station_name("Số 1 đường Giải Phóng - phường Bạch Mai - ĐHBK") == "ĐHBK - Giải Phóng"
    assert shorten_station_name("Công viên Nhân Chính - Khuất Duy Tiến") == "CV Nhân Chính"
    assert shorten_station_name("Số 46, phố Lưu Quang Vũ") == "46 Lưu Quang Vũ"
    assert shorten_station_name("Minh Khai - Bắc Từ Liêm") == "Minh Khai (BTL)"

    cfg = load_config("config.yaml")
    all_features = set(cfg["calibration"]["track_a_features"]) | set(cfg["calibration"]["track_b_features"])
    for feat in all_features:
        label = translate_feature_name(feat)
        assert label != feat, f"Feature '{feat}' missing Vietnamese UI translation"

    ts = pd.date_range("2026-01-01", periods=60 * 24, freq="1h", tz="UTC")
    df_long = pd.DataFrame({"timestamp_utc": ts, "q50": 25.0, "relative_humidity_2m": 88.0})
    smoothed, label, step_h = resample_for_display(df_long, "Tự động làm mượt (6h/ngày)", ["q50", "relative_humidity_2m"])
    assert step_h == 6
    assert "6 giờ" in label
    assert len(smoothed) < len(df_long)

    hourly, _h_label, h_step = resample_for_display(df_long, "Chi tiết từng giờ", ["q50", "relative_humidity_2m"])
    assert h_step == 1
    assert len(hourly) == len(df_long)


def test_ui_calibration_single_day_worse_than_raw_no_double_minus() -> None:
    """Verify Screen 2 does not render double-minus '--X.X%' when CQR MAE > Raw MAE."""
    at = AppTest.from_file(Path(__file__).resolve().parents[1] / "app.py", default_timeout=45)
    at.run()
    at.segmented_control(key="nav_screen").set_value("Hiệu chuẩn AI").run()
    at.selectbox[0].set_value("Tùy chọn khoảng ngày").run()
    d = pd.Timestamp("2026-02-08").date()
    at.date_input[0].set_value((d, d)).run()
    assert not at.exception
    rendered_html = " ".join(m.value for m in at.markdown)
    assert "--" not in rendered_html
