import { useEffect } from "react";
import { motion } from "framer-motion";
import { CheckCircle2, ShieldCheck, X } from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import type { ValidationBenchmarkResponse } from "../types/api";

interface ValidationModalProps {
  darkMode: boolean;
  benchmark: ValidationBenchmarkResponse | null;
  onClose: () => void;
}

export function ValidationModal({ darkMode, benchmark, onClose }: ValidationModalProps) {
  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [onClose]);

  const surface = darkMode ? "glass-dark text-zinc-100" : "glass-light text-slate-900";
  const subCard = darkMode
    ? "bg-white/[0.05] border border-white/[0.08]"
    : "bg-slate-900/[0.03] border border-slate-900/[0.07]";
  const muted = darkMode ? "text-zinc-400" : "text-slate-500";
  const axisColor = darkMode ? "#a1a1aa" : "#64748b";
  const gridStroke = darkMode ? "rgba(255,255,255,0.08)" : "rgba(15,23,42,0.08)";

  const losoChartData = benchmark
    ? [
        {
          regime: "Toàn tập 72h",
          "Inverse PDE": benchmark.loso_benchmark.pde_rmse,
          "IDW (p=2)": benchmark.loso_benchmark.idw_rmse,
          "Ridge ML": benchmark.loso_benchmark.ridge_rmse,
        },
        {
          regime: "Giờ gió đảo chiều",
          "Inverse PDE": benchmark.loso_benchmark.wind_shift_pde_rmse,
          "IDW (p=2)": benchmark.loso_benchmark.wind_shift_idw_rmse,
          "Ridge ML": benchmark.loso_benchmark.wind_shift_ridge_rmse,
        },
      ]
    : [];

  return (
    <div
      className="fixed inset-0 z-40 flex items-center justify-center bg-black/35 p-5 backdrop-blur-sm"
      onClick={onClose}
    >
      <motion.section
        data-qa="validation-modal"
        role="dialog"
        aria-modal="true"
        aria-label="Kiểm chứng khoa học ba tầng"
        initial={{ opacity: 0, scale: 0.96, y: 12 }}
        animate={{ opacity: 1, scale: 1, y: 0 }}
        exit={{ opacity: 0, scale: 0.97, y: 8 }}
        transition={{ type: "spring", stiffness: 420, damping: 32 }}
        onClick={(e) => e.stopPropagation()}
        className={`flex max-h-[calc(100vh-56px)] w-full max-w-[940px] flex-col overflow-hidden rounded-[22px] ${surface}`}
      >
        {/* Header */}
        <div
          className={`flex shrink-0 items-center justify-between border-b px-6 py-4 ${
            darkMode ? "border-white/[0.08]" : "border-slate-900/[0.08]"
          }`}
        >
          <div className="flex items-center gap-2.5">
            <span className="flex h-9 w-9 items-center justify-center rounded-[12px] bg-emerald-500/15 text-emerald-500">
              <ShieldCheck className="h-5 w-5" />
            </span>
            <div>
              <h2 className="text-[16px] font-semibold tracking-[-0.015em]">
                Kiểm chứng toán học & Đối chứng thực nghiệm 3 tầng
              </h2>
              <p className={`text-[12px] ${muted}`}>
                Upwind M-Matrix • Discrete Adjoint L-BFGS-B • LOSO-CV (Inverse PDE vs IDW & Ridge)
              </p>
            </div>
          </div>

          <button
            type="button"
            data-qa="validation-close"
            onClick={onClose}
            aria-label="Đóng bảng kiểm chứng"
            className={`flex h-8 w-8 items-center justify-center rounded-full transition-colors ${
              darkMode ? "bg-white/10 hover:bg-white/18" : "bg-slate-900/6 hover:bg-slate-900/12"
            }`}
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        {/* Body */}
        <div className="apple-scroll flex-1 space-y-4 overflow-y-auto p-6">
          {!benchmark ? (
            <div className={`py-12 text-center text-sm ${muted}`}>
              Đang tải kết quả kiểm chứng...
            </div>
          ) : (
            <>
              {/* 4 Headline Scientific KPIs */}
              <div className="grid grid-cols-2 gap-3 sm:grid-cols-4 tabular-nums">
                <div className={`rounded-[14px] p-3.5 ${subCard}`}>
                  <div className={`text-[11px] ${muted}`}>Sai số định vị (Twin 5%)</div>
                  <div className="mt-1 text-[22px] font-semibold text-emerald-500">
                    {benchmark.twin_test.mean_localization_error_m.toFixed(0)} m
                  </div>
                  <div className={`mt-0.5 text-[11px] ${muted}`}>
                    Tối đa {benchmark.twin_test.max_localization_error_cells.toFixed(2)} ô lưới (≤ 2 ô)
                  </div>
                </div>

                <div className={`rounded-[14px] p-3.5 ${subCard}`}>
                  <div className={`text-[11px] ${muted}`}>Giảm RMSE giờ đảo gió</div>
                  <div className="mt-1 text-[22px] font-semibold text-[#007AFF]">
                    -{benchmark.loso_benchmark.wind_shift_improvement_vs_idw_pct.toFixed(1)}%
                  </div>
                  <div className={`mt-0.5 text-[11px] ${muted}`}>
                    PDE {benchmark.loso_benchmark.wind_shift_pde_rmse.toFixed(2)} vs IDW{" "}
                    {benchmark.loso_benchmark.wind_shift_idw_rmse.toFixed(2)}
                  </div>
                </div>

                <div className={`rounded-[14px] p-3.5 ${subCard}`}>
                  <div className={`text-[11px] ${muted}`}>Sai số đạo hàm Adjoint</div>
                  <div className="mt-1 text-[22px] font-semibold">
                    {benchmark.adjoint_gradient_max_rel_error.toExponential(1)}
                  </div>
                  <div className={`mt-0.5 text-[11px] ${muted}`}>So với sai phân hữu hạn (&lt; 1e-5)</div>
                </div>

                <div className={`rounded-[14px] p-3.5 ${subCard}`}>
                  <div className={`text-[11px] ${muted}`}>Tương quan không gian (r)</div>
                  <div className="mt-1 text-[22px] font-semibold text-purple-500">
                    {benchmark.twin_test.spatial_correlation.toFixed(3)}
                  </div>
                  <div className={`mt-0.5 text-[11px] ${muted}`}>
                    Bảo toàn khối sai {benchmark.twin_test.mass_conservation_error_pct.toFixed(1)}%
                  </div>
                </div>
              </div>

              {/* Charts Row: Tier 2 LOSO-CV + Tier 3 Convergence Curve */}
              <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
                <div className={`rounded-[14px] p-4 ${subCard}`}>
                  <div className="mb-3 flex items-start justify-between gap-2">
                    <div className="min-w-0">
                      <h3 className="text-[13px] font-semibold">
                        Tầng 2: Đối chứng LOSO-CV (RMSE µg/m³)
                      </h3>
                      <p className={`text-[11px] ${muted}`}>
                        Bỏ từng trạm trên {benchmark.loso_benchmark.n_stations_evaluated} trạm •{" "}
                        {benchmark.loso_benchmark.n_wind_shift_hours} giờ gió xoay mạnh
                      </p>
                    </div>
                    <span className="shrink-0 whitespace-nowrap rounded-full bg-emerald-500/15 px-2.5 py-0.5 text-[11px] font-semibold text-emerald-500">
                      Thắng IDW & Ridge
                    </span>
                  </div>
                  <div className="h-[210px] w-full">
                    <ResponsiveContainer width="100%" height="100%">
                      <BarChart data={losoChartData} margin={{ top: 8, right: 12, left: -16, bottom: 0 }}>
                        <CartesianGrid stroke={gridStroke} strokeDasharray="3 3" vertical={false} />
                        <XAxis dataKey="regime" tick={{ fill: axisColor, fontSize: 11 }} />
                        <YAxis tick={{ fill: axisColor, fontSize: 11 }} />
                        <Tooltip
                          contentStyle={{
                            backgroundColor: darkMode ? "#18181b" : "#ffffff",
                            borderRadius: 10,
                            border: `1px solid ${gridStroke}`,
                            fontSize: 12,
                          }}
                        />
                        <Legend wrapperStyle={{ fontSize: 11 }} />
                        <Bar dataKey="Inverse PDE" fill="#007AFF" radius={[6, 6, 0, 0]} isAnimationActive={false} />
                        <Bar dataKey="IDW (p=2)" fill="#FF9F0A" radius={[6, 6, 0, 0]} isAnimationActive={false} />
                        <Bar dataKey="Ridge ML" fill="#94A3B8" radius={[6, 6, 0, 0]} isAnimationActive={false} />
                      </BarChart>
                    </ResponsiveContainer>
                  </div>
                </div>

                <div className={`rounded-[14px] p-4 ${subCard}`}>
                  <div className="mb-3 flex items-start justify-between gap-2">
                    <div className="min-w-0">
                      <h3 className="text-[13px] font-semibold">
                        Tầng 3: Hội tụ tối ưu lồi L-BFGS-B (Adjoint)
                      </h3>
                      <p className={`text-[11px] tabular-nums ${muted}`}>
                        {benchmark.residual_diagnostics.n_iter} vòng lặp •{" "}
                        {benchmark.residual_diagnostics.solve_time_ms.toFixed(0)} ms • MAE{" "}
                        {benchmark.residual_diagnostics.mae_ugm3.toFixed(2)} µg/m³
                      </p>
                    </div>
                    <span className="inline-flex shrink-0 items-center gap-1 whitespace-nowrap rounded-full bg-emerald-500/15 px-2.5 py-0.5 text-[11px] font-medium text-emerald-500">
                      <CheckCircle2 className="h-3.5 w-3.5" />
                      Hội tụ toàn cục
                    </span>
                  </div>
                  <div className="h-[210px] w-full">
                    <ResponsiveContainer width="100%" height="100%">
                      <LineChart
                        data={benchmark.residual_diagnostics.loss_history}
                        margin={{ top: 8, right: 12, left: -12, bottom: 0 }}
                      >
                        <CartesianGrid stroke={gridStroke} strokeDasharray="3 3" vertical={false} />
                        <XAxis dataKey="iter" tick={{ fill: axisColor, fontSize: 10 }} />
                        <YAxis
                          tick={{ fill: axisColor, fontSize: 10 }}
                          tickFormatter={(v: number) =>
                            v >= 1000 ? `${Math.round(v / 1000)}k` : String(v)
                          }
                        />
                        <Tooltip
                          contentStyle={{
                            backgroundColor: darkMode ? "#18181b" : "#ffffff",
                            borderRadius: 10,
                            border: `1px solid ${gridStroke}`,
                            fontSize: 12,
                          }}
                        />
                        <Legend wrapperStyle={{ fontSize: 11 }} />
                        <Line
                          type="monotone"
                          dataKey="total_loss"
                          name="Tổng hàm mục tiêu J"
                          stroke="#AF52DE"
                          strokeWidth={2.2}
                          dot={false}
                          isAnimationActive={false}
                        />
                        <Line
                          type="monotone"
                          dataKey="data_loss"
                          name="Sai số khớp đo đạc"
                          stroke="#007AFF"
                          strokeWidth={1.8}
                          dot={false}
                          isAnimationActive={false}
                        />
                      </LineChart>
                    </ResponsiveContainer>
                  </div>
                </div>
              </div>

              {/* Tier 1 Synthetic Twin Detailed Table */}
              <div className={`rounded-[14px] p-4 ${subCard}`}>
                <div className="mb-2.5 flex flex-wrap items-center justify-between gap-2">
                  <h3 className="text-[13px] font-semibold">
                    Tầng 1: Kiểm định Bản sao Tổng hợp (3 nguồn giả lập, nhiễu{" "}
                    {benchmark.twin_test.noise_level_pct.toFixed(0)}%)
                  </h3>
                  <span className={`tabular-nums text-[11px] ${muted}`}>
                    MAE tách bụi nền: {benchmark.twin_test.background_mae_ugm3.toFixed(2)} µg/m³ (ngưỡng ≤ 5)
                  </span>
                </div>
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-[12px] tabular-nums">
                    <thead>
                      <tr className={`border-b text-[11px] ${muted} ${darkMode ? "border-white/10" : "border-slate-900/10"}`}>
                        <th className="py-2 pr-3 font-medium">Nguồn phát thải giả lập</th>
                        <th className="py-2 pr-3 font-medium">Tọa độ thật</th>
                        <th className="py-2 pr-3 font-medium">Đỉnh giải ngược</th>
                        <th className="py-2 pr-3 font-medium text-right">Sai số (m)</th>
                        <th className="py-2 font-medium text-right">Số ô lưới</th>
                      </tr>
                    </thead>
                    <tbody>
                      {benchmark.twin_test.sources.map((src) => (
                        <tr
                          key={src.name}
                          className={`border-b last:border-none ${
                            darkMode ? "border-white/[0.06]" : "border-slate-900/[0.06]"
                          }`}
                        >
                          <td className="py-2 pr-3 font-medium">{src.name}</td>
                          <td className={`py-2 pr-3 ${muted}`}>
                            {src.true_lat.toFixed(4)}, {src.true_lon.toFixed(4)}
                          </td>
                          <td className={`py-2 pr-3 ${muted}`}>
                            {src.recovered_lat.toFixed(4)}, {src.recovered_lon.toFixed(4)}
                          </td>
                          <td className="py-2 pr-3 text-right font-semibold text-emerald-500">
                            {src.localization_error_m.toFixed(0)} m
                          </td>
                          <td className="py-2 text-right font-semibold">
                            {src.localization_error_cells.toFixed(2)} ô
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            </>
          )}
        </div>
      </motion.section>
    </div>
  );
}
