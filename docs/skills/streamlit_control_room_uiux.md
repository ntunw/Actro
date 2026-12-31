# Skill: Streamlit Light Data Control Room UI/UX

Tài liệu chuẩn hóa thiết kế giao diện dành cho các hệ thống giám sát dữ liệu, hiệu chuẩn ML và quy hoạch kỹ thuật xây dựng trên **Streamlit + Plotly** theo phong cách **Light Data Control Room** (lấy cảm hứng từ Linear Light, Datadog Light và Grafana Light).

---

## 1. Triết lý & Phân cấp 3 giây đầu

Người vận hành hoặc kỹ sư trưởng phải nắm bắt được **trạng thái toàn hệ thống trong 3 giây đầu** ở mỗi màn hình:

1. **Top Bar gọn (Single Row):** Tên hệ thống + phụ đề 1 dòng bên trái; 2 status pill ngắn gọn bên phải (quy mô dữ liệu thật + trạng thái sức khỏe mô hình). Không đẩy bộ lọc hoặc disclaimer dài lên header.
2. **Primary Navigation:** `st.segmented_control` nằm ngang cố định 4–6 mục, không dùng sidebar mặc định khi không cần thiết để giữ trọn chiều ngang cho biểu đồ & bản đồ.
3. **Header màn hình:** `st.subheader` (ngắn gọn, 4–7 từ) + `st.caption` (1 câu nêu rõ phạm vi dữ liệu & mục đích).
4. **Dải KPI 4 cột đồng cao (Equal-Height Strip):** Đặt ngay trên biểu đồ chính. Mọi thẻ trong cùng hàng phải có cùng chiều cao (`display: flex; flex-direction: column; justify-content: space-between; min-height: 112px;`).
5. **Vùng nội dung chính (Above the Fold):** Ưu tiên tỷ lệ dữ liệu/mực (data-ink ratio) cao — 1 biểu đồ/bản đồ chính bên trái hoặc toàn chiều ngang, kết hợp bảng tóm tắt ngắn hoặc callout kết luận có hành động cụ thể.

---

## 2. Design Tokens (Màu sắc, Bề mặt & Độ tương phản WCAG AA >= 4.5:1)

### 2.1. Bề mặt & Trung tính
| Token | Hex | Vai trò |
|---|---|---|
| `SURFACE_APP` | `#F8FAFC` | Nền toàn trang (Slate 50) — dịu mắt, giảm chói |
| `SURFACE_CARD` | `#FFFFFF` | Nền thẻ KPI, khung biểu đồ, callout |
| `SURFACE_MUTED` | `#F1F5F9` | Hover pill, nền trung tính (Slate 100) |
| `BORDER_SUBTLE` | `#E2E8F0` | Viền thẻ & đường lưới biểu đồ (Slate 200) |
| `BORDER_STRONG` | `#CBD5E1` | Viền hoverlabel Plotly & control focus (Slate 300) |
| `TEXT_PRIMARY` | `#0F172A` | Tiêu đề, giá trị KPI, ground truth (Slate 900, tương phản ~16:1 trên trắng) |
| `TEXT_SECONDARY` | `#475569` | Nhãn phụ, body text (Slate 600, tương phản ~7.5:1) |
| `TEXT_MUTED` | `#475569` | Caption, KPI label (Slate 600, tương phản ~7.5:1 — nâng từ `#64748B` để dư chuẩn WCAG AA+) |

### 2.2. Chuỗi dữ liệu & Trạng thái cảm biến 5 cấp độ (Ngữ nghĩa bất biến)
Không bao giờ đảo nghĩa màu giữa các màn hình:

| Ngữ nghĩa | Mã màu | Nền pill | Ký hiệu marker | Ghi chú |
|---|---|---|---|---|
| `HEALTHY` / AI Calibrated (`q50`) / Tích cực | `#0F766E` (Teal 700) | `#ECFDF5` | `circle` | Độ tương phản cao, phân biệt rõ với đỏ/cam cho người mù màu |
| Reference Ground-Truth / Anchor | `#0F172A` (Slate 900) | `#F1F5F9` | `circle` | Nét liền đậm `2.1px` làm đường chuẩn đối chiếu |
| CQR Band (`q10–q90`) | `rgba(15, 118, 110, 0.14)` | — | fill | Mờ nhẹ, không che khuất đường dữ liệu |
| `SUSPECT_DRIFT` / Cảnh báo nhẹ | `#D97706` (Amber 600) | `#FFFBEB` | `circle` (`4px`) | Tránh dùng vàng chanh thiếu tương phản |
| `FAULT_FLATLINE` / Kẹt giá trị | `#7C3AED` (Violet 600) | `#F5F3FF` | `square` (`7px`) | Khác cả màu lẫn hình dạng so với `SPIKE` |
| `FAULT_SPIKE` / Raw Error / Tiêu cực | `#E11D48` (Rose 600) | `#FFF1F2` | `diamond` (`8px`) | Nổi bật ngay cả khi dày đặc điểm |
| `OFFLINE` / Trạm lịch sử ngừng chạy | `#94A3B8` (Slate 400) | `#F1F5F9` | `circle` (`9px`) | Thu về nền để trạm hoạt động nổi bật |
| Nền độ ẩm cao (`RH >= 85%`) | `rgba(37, 99, 235, 0.08)` | — | `vrect` | Lớp `layer="below"`, `line_width=0` |

---

## 3. Thang Typography & Nhịp Spacing (8px Grid)

- **Font stack:** Hệ thống sans-serif sạch hỗ trợ đầy đủ dấu tiếng Việt (`"Inter", "Segoe UI", "Roboto", system-ui, sans-serif`).
- **Số liệu KPI & Bảng:** BẮT BUỘC bật `font-variant-numeric: tabular-nums;` để các chữ số thẳng hàng khi thay đổi filter/slider.
- **Scale:**
  - Brand Title: `1.55rem` (`800`, `letter-spacing: -0.025em`, `line-height: 1.15`)
  - KPI Value: `1.6rem` (`700`, `line-height: 1.15`, `tabular-nums`)
  - Section Title (`h3`/`h5`): `1.05rem–1.25rem` (`700`)
  - Body / Callout: `0.88rem` (`line-height: 1.55`)
  - KPI Label / Badge: `0.76rem–0.80rem` (`600`)
- **Spacing:** Bội số `4px` / `8px`: card padding `16px 18px`, border-radius `12px` (card), `8px` (button/pill control), `999px` (status pill), khoảng cách giữa cột dùng mặc định `st.columns` kèm `margin-bottom: 12px` trên `.exec-kpi-card`.

---

## 4. Chuẩn Template Plotly Thống nhất (`actro_light`)

- Đăng ký 1 template duy nhất trong `plotly.io.templates["actro_light"]` (tách trong `src/ui_theme.py`) để mọi biểu đồ tự động đồng nhất:
  - `paper_bgcolor="#FFFFFF"`, `plot_bgcolor="#FFFFFF"`
  - `xaxis`: ẩn lưới dọc (`showgrid=False`), đường trục mảnh `#E2E8F0`, `automargin=True`
  - `yaxis`: lưới ngang mảnh `#E2E8F0`, ẩn trục dọc (`showline=False`), `automargin=True`
  - `hoverlabel`: nền `#FFFFFF`, viền `#CBD5E1`, chữ `#0F172A`, dễ đọc tiếng Việt có dấu
  - `legend`: nằm ngang phía trên vùng vẽ (`y=1.02`, `yanchor="bottom"`, `x=0.0`), đặt `margin.t >= 52` khi có cả tiêu đề lẫn legend để **tuyệt đối không chồng lấn**
- **Trung thực khoảng trống dữ liệu (Gap Honesty):** `resample_for_display()` giữ nguyên `NaN` trên lưới đều và mọi đường thời gian bật `connectgaps=False` để không nối đường giả xuyên qua khoảng mất tín hiệu kéo dài.
- **Biểu đồ thanh ngang (như TreeSHAP tiếng Việt):** Luôn bật `automargin=True` trên `yaxis`, `cliponaxis=False` cho `textposition="outside"`, và chừa `margin.r >= 56` để nhãn `+12.3` không bao giờ bị cắt biên phải.
- **Bản đồ `Scattermap` (`carto-positron`):** Dùng `style_plotly_map()` để áp dụng chung template `actro_light`, tự động tính bounding-box `center` & `zoom` bao trọn toàn bộ điểm (không cắt trạm vùng ven như Đông Anh), giữ nguyên dòng bản quyền OpenStreetMap/CARTO, dùng `textposition` thông minh tránh chồng nhãn và `html.escape()` mọi chuỗi API trong tooltip.

---

## 5. Bảo vệ Responsive (`1440x900` & `1280x720`) và Chống Lỗi Tiếng Việt

- Không để `header[data-testid="stHeader"]` che khuất `.exec-topbar-brand` hay `.exec-topbar-badges`.
- Không đặt `min-width` cứng cho cột bên trong `st.columns`; cho phép `.exec-topbar-badges` dùng `flex-wrap: wrap` để không tràn ngang ở `1280px`; status pill hiển thị chấm màu `::before` kèm chữ để không phụ thuộc màu đơn thuần.
- Định dạng delta đúng logic dấu & màu:
  - Khi AI giảm sai số (`mae_drop_pct >= 0`): `-{x:.1f}% sai số` màu `positive` (Teal).
  - Khi AI tăng sai số (`mae_drop_pct < 0`): `+{abs(x):.1f}% sai số` màu `negative` (Rose-Red). **Cấm định dạng `--X.X%`.**
- Mọi tên trạm dài trong bảng tổng quan phải rút gọn bằng từ điển tường minh (`shorten_station_name`) và vẫn giữ tên đầy đủ trong tooltip/selectbox.
- Bổ sung guard cho mọi `empty state` (`ranked_df.empty`, `plot_df.empty`, `rank_val is None`) bằng thông báo ngắn rõ hành động.
- Tôn trọng `@media (prefers-reduced-motion: reduce)` cho mọi CSS transition.

---

## 6. Anti-Patterns Cần Tránh

1. **CSS Hack giòn dễ vỡ:** Không selector sâu theo hash class sinh tự động của Emotion/Streamlit (ví dụ `.st-emotion-cache-xyz123`). Chỉ dùng class ngữ nghĩa tự khai báo (`exec-*`) và `data-testid` ổn định tối thiểu.
2. **Inline HTML không kiểm soát:** Mọi chuỗi động đưa vào `st.markdown(..., unsafe_allow_html=True)` phải đi qua `html.escape()`, validate allow-list cho class modifier (`delta_type`), và thoát ký tự `$` (`&#36;`) để tránh Streamlit/KaTeX hiểu nhầm thành công thức toán học.
3. **Quá tải thông tin (Spaghetti / Wall of text):** Làm mượt hiển thị khi dải thời gian `> 21 ngày` (6h/ngày) nhưng luôn tính KPI từ dữ liệu 1 giờ gốc và ghi rõ trong caption.
4. **Hardcode số liệu thực nghiệm trong callout HTML:** Mọi phần trăm, số trạm, độ lệch, ngân sách phải đọc động từ artifact JSON/CSV & `config.yaml`.

---

## 7. Tham chiếu mở rộng
- Bản chuyển thể chọn lọc từ `nextlevelbuilder/ui-ux-pro-max-skill`: [`docs/skills/streamlit_ui_ux_pro_max.md`](./streamlit_ui_ux_pro_max.md)
- Workspace skill Antigravity: [`.agents/skills/ui-ux-pro-max/SKILL.md`](../../.agents/skills/ui-ux-pro-max/SKILL.md)
