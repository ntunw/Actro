# Chuyển thể `ui-ux-pro-max-skill` cho Stack Streamlit + Plotly (`Actro`)

> **Nguồn gốc:** Chuyển thể có chọn lọc từ [`nextlevelbuilder/ui-ux-pro-max-skill`](https://github.com/nextlevelbuilder/ui-ux-pro-max-skill) (chạy truy vấn thực tế trên `scripts/search.py` với `--design-system --density 8 --variance 3 --motion 1`, `--domain chart`, `--domain ux` và đối chiếu `README.md`, `agent.json`, `skill-content.md`).
>
> **Quy tắc lọc:** CHỈ giữ các nguyên lý thiết kế bền vững dùng được cho **Streamlit + Plotly offline-first** của `Actro`. **LOẠI BỎ** hoàn toàn mã React/Next.js/Tailwind/Swift/Flutter, GSAP/ScrollTrigger, Google Fonts CDN bắt buộc online, bảng màu dark-mode trái ngược Light Executive Theme, và mọi hack CSS theo hash class sinh tự động của Emotion/Streamlit.

---

## 1. Thành phần đã nạp & Thành phần bị loại bỏ

| Nhóm từ `ui-ux-pro-max-skill` | Quyết định | Lý do áp dụng cho `Actro` |
|---|---|---|
| **App Shell (`density=8`) + Minimalism & Swiss Style** | **GIỮ** | Tối ưu tốc độ quét 3 giây đầu (Top Nav → Filter → KPI Strip → Chart/Map → Table), không dùng bố cục landing marketing. |
| **WCAG AA Contrast (`>= 4.5:1`) & Semantic Tokens** | **GIỮ** | Nâng `.exec-kpi-label` và `.exec-topbar-sub` lên `#475569` (~7.5:1 trên nền trắng), giữ `#0F172A` (~16:1) cho tiêu đề & số liệu. |
| **Non-Color-Only Encoding** | **GIỮ** | Pill trạng thái thêm chấm CSS `::before` + nhãn chữ rõ; đường thời gian phân biệt bằng nét liền/đứt/chấm; điểm lỗi phân biệt cả màu lẫn hình dạng (`diamond`, `square`, `circle`). |
| **Map Attribution, Safe Popups & Bounds** | **GIỮ** | Giữ nguyên attribution OpenStreetMap/CARTO, `html.escape()` mọi popup/hovertext, tự động tính tâm & zoom bao trọn toàn bộ điểm (không cắt `#1 Đông Anh`). |
| **Time-Series with Confidence Band & Gap Honesty** | **GIỮ** | Dải `[q10–q90]` mờ 14%, giữ `NaN` khi resample và bật `connectgaps=False` để không nối đường giả xuyên qua khoảng mất tín hiệu 5 tháng. |
| **Compact Labels, Resilient Text & Tabular Numerals** | **GIỮ** | `tabular-nums` cho mọi KPI/pill; pill `white-space: nowrap` trong flex-wrap container; rút gọn tên trạm dài kèm tên đầy đủ ở tooltip/selectbox. |
| **React/Next.js/Tailwind/shadcn/Native Stacks** | **LOẠI** | Không khớp stack Python/Streamlit của `Actro`. |
| **GSAP / ScrollTrigger / Google Fonts `@import`** | **LOẠI** | Không tương thích kiến trúc offline-first và rerender Streamlit. |
| **Script `.py` tìm kiếm gốc của repo nguồn** | **LOẠI** khỏi repo | Không chép vào `.agents/` để tránh rác và giữ `ruff check .` sạch 0 lỗi; chỉ lưu bản Markdown thuần. |

---

## 2. 5 Nguyên tắc đắt giá nhất áp dụng trực tiếp cho `Actro`

1. **Clearance & Scan Hierarchy chuẩn App Shell (không bị che header Streamlit):**
   Collapse `header[data-testid="stHeader"]` sạch sẽ (giữ an toàn nút/không che `.exec-topbar-brand`), nhịp spacing bội số `4px/8px`, và giữ dải 4 KPI đồng cao (`flex`, `justify-content: space-between`) ngay trên biểu đồ chính.
2. **Độ tương phản WCAG AA+ (`>= 4.5:1`) & Mã hóa đa kênh (không chỉ dựa vào màu):**
   Dùng `#0F172A` / `#475569` trên nền `#FFFFFF` / `#F8FAFC`. Trạng thái cảm biến và chuỗi dự báo luôn phân biệt bằng **màu + nét/hình dạng + nhãn chữ tiếng Việt** (`HEALTHY`, `SUSPECT_DRIFT`, `FAULT_FLATLINE`, `FAULT_SPIKE`, `OFFLINE`).
3. **Trung thực dữ liệu trên biểu đồ thời gian (Gap Honesty + Confidence Band):**
   Mọi đường chuỗi thời gian trên `Calibration` & `Fault Diagnosis` đặt `connectgaps=False` và giữ `NaN` sau resampling để hiển thị đúng khoảng trống mất tín hiệu thay vì nối thẳng giả tạo. Dải tin cậy `q10–q90` dùng opacity `14%` không che đường dữ liệu thật.
4. **Chuẩn bản đồ Web (Auto-fit Bounds + Attribution + Safe HTML):**
   Mọi bản đồ `Scattermap` đi qua hàm `style_plotly_map()` tự tính bounding-box + mức `zoom` vừa khung để **100% điểm (kể cả Đông Anh phía Bắc) hiển thị trọn vẹn**, giữ nguyên dòng bản quyền `© OpenStreetMap contributors © CARTO`, tránh chồng chữ giữa các nhãn `#1`–`#5` và thoát XSS bằng `html.escape()`.
5. **Chống giật & tràn chữ tiếng Việt ở cả `1440x900` lẫn `1280x720`:**
   Bật `font-variant-numeric: tabular-nums` trên toàn bộ KPI/pill/delta, dùng `flex-wrap: wrap` cho dải status pill, `automargin=True` + `margin.r >= 56` cho biểu đồ ngang TreeSHAP, và đảm bảo mọi nút/tab hỗ trợ `prefers-reduced-motion`.

---

## 3. Liên kết tài liệu liên quan trong repository

- Skill workspace cho Antigravity: [`.agents/skills/ui-ux-pro-max/SKILL.md`](../../.agents/skills/ui-ux-pro-max/SKILL.md)
- Thiết kế hệ thống Light Data Control Room của `Actro`: [`docs/skills/streamlit_control_room_uiux.md`](./streamlit_control_room_uiux.md)
- Design Tokens & Plotly template thực thi: [`src/ui_theme.py`](../../src/ui_theme.py) và [`src/assets/styles.css`](../../src/assets/styles.css)
