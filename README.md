# Hanoi Urban Air Quality — Inverse Advection–Diffusion PDE Engine

Hệ thống truy vết nguồn phát thải bụi mịn PM2.5, tái tạo trường nồng độ siêu phân giải (`40×40` lưới UTM 48N ~560 m), tối ưu hóa mạng lưới cảm biến theo Ma trận Thông tin Fisher và thẩm định tọa độ theo hướng gió (**Wind-Aware Site Audit**) cho TP. Hà Nội.

## Kiến trúc hệ thống

- **`backend/physics/`**:
  - `grid.py`: Lưới phẳng `40×40` UTM Zone 48N (`EPSG:32648`, `lat 20.92..21.12`, `lon 105.72..105.94`), toán tử quan sát song tuyến tính $\mathbf{H}_t$, mặt nạ sông Hồng / hồ Tây.
  - `pde_solver.py`: Sơ đồ sai phân ngược dòng bậc nhất (First-Order Upwind M-Matrix) lưu dạng CSC + phân rã SuperLU (`~4.25 ms/giờ`), bảo đảm nghiệm không âm tuyệt đối ở mọi số Péclet.
  - `inverse_solver.py`: Chồng đa hướng gió (Multi-Wind Stacking), phương pháp Hệ Liên hợp (Discrete Adjoint, sai số đạo hàm `4.3e-9`) và bộ giải tối ưu lồi `L-BFGS-B` với điều chuẩn thưa $\ell_1$ + mượt không gian 2D + mượt nền khu vực $C_{\text{bg}, t}$.
  - `sensor_optimizer.py`: Tối ưu hóa đặt thêm $K$ cảm biến theo chuẩn Bayesian D-Optimality (Matrix Determinant Lemma + cập nhật Sherman–Morrison–Woodbury).
  - `validation.py`: Khung kiểm định khoa học 3 tầng (Synthetic Twin Test, LOSO-CV đối chứng IDW & Ridge, và chẩn đoán hội tụ phần dư).
- **`backend/ingestion/`**: Pipeline khí tượng thực từ Open-Meteo (`wind_speed_10m`, `wind_direction_10m`, `boundary_layer_height`, `precipitation`), đầu nối OpenAQ v3, bộ lọc QC 4 quy tắc và lưu trữ DuckDB/Parquet (`data/hanoi_snapshot.parquet`).
- **`backend/api/`**: Dịch vụ FastAPI + Pydantic v2 với bộ nhớ đệm khởi động ấm (`335 ms`, phản hồi `< 10 ms`) gồm 6 endpoint (`/api/health`, `/api/state`, `/api/inversion`, `/api/sensors/optimize`, `/api/audit/site`, `/api/validation/benchmark`).
- **`frontend/`**: Ứng dụng web 2D (Vite + React 18 + TypeScript strict + Tailwind CSS + MapLibre GL + Deck.gl 2D + Recharts + Framer Motion) thiết kế theo chuẩn Apple HIG (Light/Dark Mode).

## Khởi chạy nhanh (2 lệnh)

**1. Khởi chạy FastAPI Backend (`http://127.0.0.1:8000`):**
```bash
python3 -m uvicorn backend.api.main:app --host 127.0.0.1 --port 8000
```

**2. Khởi chạy Frontend (`http://127.0.0.1:5173`):**
```bash
cd frontend && npm run dev
```

## Kiểm thử & Kiểm định

```bash
ruff check backend && mypy backend && pytest -q --tb=short
cd frontend && npx tsc --noEmit && npm run build
python3 scripts/qa_verify.py
```

Xem chi tiết kết quả kiểm định và báo cáo phản biện tại [`MORNING_SUMMARY.md`](MORNING_SUMMARY.md) và [`AUDIT_REPORT.md`](AUDIT_REPORT.md).
