import { AnimatePresence, motion } from "framer-motion";
import {
  ArrowLeft,
  ArrowUp,
  ChevronRight,
  Compass,
  Flame,
  Info,
  Layers,
  MapPin,
  PanelRightOpen,
  Radio,
  ShieldAlert,
  Sparkles,
} from "lucide-react";
import {
  Area,
  AreaChart,
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import type {
  HealthResponse,
  HourlyStateResponse,
  InversionResponse,
  SensorOptimizeResponse,
  SiteAuditResponse,
  ViewMode,
} from "../types/api";
import { riskBadgeColor } from "../lib/colors";

interface InspectorSheetProps {
  mode: ViewMode;
  darkMode: boolean;
  open: boolean;
  onToggleOpen: () => void;
  health: HealthResponse | null;
  inversion: InversionResponse | null;
  hourlyState: HourlyStateResponse | null;
  sensors: SensorOptimizeResponse | null;
  sensorBudgetK: number;
  excludeWater: boolean;
  sensorsLoading: boolean;
  siteAudit: SiteAuditResponse | null;
  siteAuditLoading: boolean;
  onClearSiteAudit: () => void;
  onSensorBudgetChange: (k: number) => void;
  onToggleExcludeWater: (val: boolean) => void;
  onFocusCoordinate: (lat: number, lon: number, triggerAudit?: boolean) => void;
}

export function InspectorSheet({
  mode,
  darkMode,
  open,
  onToggleOpen,
  health,
  inversion,
  hourlyState,
  sensors,
  sensorBudgetK,
  excludeWater,
  sensorsLoading,
  siteAudit,
  siteAuditLoading,
  onClearSiteAudit,
  onSensorBudgetChange,
  onToggleExcludeWater,
  onFocusCoordinate,
}: InspectorSheetProps) {
  const surface = darkMode ? "glass-dark text-zinc-100" : "glass-light text-slate-900";
  const subCard = darkMode
    ? "bg-white/[0.05] border border-white/[0.07]"
    : "bg-slate-900/[0.035] border border-slate-900/[0.06]";
  const mutedText = darkMode ? "text-zinc-400" : "text-slate-500";
  const axisColor = darkMode ? "#a1a1aa" : "#64748b";
  const gridStroke = darkMode ? "rgba(255,255,255,0.08)" : "rgba(15,23,42,0.08)";

  if (!open) {
    return (
      <button
        type="button"
        data-qa="inspector-reopen"
        onClick={onToggleOpen}
        aria-label="Mở bảng phân tích"
        className={`fixed top-4 right-4 z-20 flex h-11 items-center gap-2 rounded-full px-3.5 text-[13px] font-medium transition-transform hover:scale-[1.02] ${surface}`}
      >
        <PanelRightOpen className="h-4 w-4" />
        <span>Phân tích</span>
      </button>
    );
  }

  const showSiteAudit = Boolean(siteAudit || siteAuditLoading);
  const showSensors = !showSiteAudit && mode === "sensors";

  const flowAngleDeg = hourlyState
    ? (Math.atan2(hourlyState.wind_u_ms, hourlyState.wind_v_ms) * 180) / Math.PI
    : 225;

  return (
    <aside
      data-qa="right-inspector"
      aria-label="Bảng phân tích chi tiết"
      className={`fixed top-4 right-4 z-20 flex max-h-[calc(100vh-32px)] w-[356px] flex-col overflow-hidden rounded-[20px] ${surface}`}
    >
      {/* Header */}
      <div
        className={`flex shrink-0 items-center justify-between gap-2 border-b px-4 py-3 ${
          darkMode ? "border-white/[0.08]" : "border-slate-900/[0.07]"
        }`}
      >
        <div className="min-w-0">
          <div className="flex items-center gap-1.5">
            {showSiteAudit ? (
              <MapPin className="h-4 w-4 shrink-0 text-[#007AFF]" />
            ) : showSensors ? (
              <Radio className="h-4 w-4 shrink-0 text-emerald-500" />
            ) : (
              <Layers className="h-4 w-4 shrink-0 text-orange-500" />
            )}
            <h2 className="truncate text-[14px] font-semibold tracking-[-0.01em]">
              {showSiteAudit
                ? "Thẩm định tọa độ theo gió"
                : showSensors
                  ? "Tối ưu mạng cảm biến Fisher"
                  : "Tổng quan khí quyển Hà Nội"}
            </h2>
          </div>
          <p className={`mt-0.5 truncate text-[11px] ${mutedText}`}>
            {showSiteAudit && siteAudit
              ? `${siteAudit.district} • Ô lưới [${siteAudit.grid_cell[0]}, ${siteAudit.grid_cell[1]}]`
              : showSensors
                ? "Tiêu chuẩn D-Optimality (Ma trận Fisher)"
                : health
                  ? `Lưới ${health.grid.nx}×${health.grid.ny} (~${Math.round(health.grid.dx_m)} m) • ${health.n_stations} trạm`
                  : "Đang nạp lưới tính toán UTM 48N..."}
          </p>
        </div>

        <button
          type="button"
          data-qa="inspector-collapse"
          onClick={onToggleOpen}
          aria-label="Thu gọn bảng phân tích"
          className={`flex h-7 w-7 shrink-0 items-center justify-center rounded-full transition-colors ${
            darkMode ? "hover:bg-white/10 text-zinc-400" : "hover:bg-slate-900/8 text-slate-500"
          }`}
        >
          <ChevronRight className="h-4 w-4" />
        </button>
      </div>

      {/* Scrollable Body */}
      <div className="apple-scroll flex-1 overflow-y-auto px-4 py-3.5">
        <AnimatePresence mode="wait">
          {showSiteAudit ? (
            <motion.div
              key="site-audit"
              initial={{ opacity: 0, x: 14 }}
              animate={{ opacity: 1, x: 0 }}
              exit={{ opacity: 0, x: -10 }}
              transition={{ duration: 0.2 }}
              className="space-y-3"
              data-qa="site-audit-panel"
            >
              <button
                type="button"
                data-qa="site-audit-back"
                onClick={onClearSiteAudit}
                className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-[12px] font-medium transition-colors ${
                  darkMode
                    ? "bg-white/8 text-zinc-200 hover:bg-white/14"
                    : "bg-slate-900/6 text-slate-700 hover:bg-slate-900/10"
                }`}
              >
                <ArrowLeft className="h-3.5 w-3.5" />
                <span>Quay lại tổng quan</span>
              </button>

              {siteAuditLoading || !siteAudit ? (
                <div className="space-y-2.5 py-4">
                  <div className={`h-20 animate-pulse rounded-[12px] ${subCard}`} />
                  <div className={`h-28 animate-pulse rounded-[12px] ${subCard}`} />
                  <div className={`h-24 animate-pulse rounded-[12px] ${subCard}`} />
                </div>
              ) : (
                <>
                  {/* Coordinate & Modeled PM2.5 Hero */}
                  <div className={`rounded-[14px] p-3.5 ${subCard}`}>
                    <div className="flex items-start justify-between gap-2">
                      <div>
                        <div className="text-[15px] font-semibold leading-tight">
                          {siteAudit.district}
                        </div>
                        <div className={`mt-0.5 tabular-nums text-[11px] ${mutedText}`}>
                          {siteAudit.lat.toFixed(4)}°N, {siteAudit.lon.toFixed(4)}°E
                        </div>
                      </div>
                      <span
                        className={`rounded-full px-2.5 py-0.5 text-[11px] font-semibold ${
                          riskBadgeColor(siteAudit.modeled_pm25_mean_ugm3).bg
                        } ${riskBadgeColor(siteAudit.modeled_pm25_mean_ugm3).text}`}
                      >
                        {siteAudit.risk_level_vi}
                      </span>
                    </div>

                    <div className="mt-3 flex items-baseline justify-between">
                      <div>
                        <div className="tabular-nums text-[28px] font-semibold tracking-[-0.02em] leading-none">
                          {siteAudit.modeled_pm25_mean_ugm3.toFixed(1)}
                          <span className={`ml-1 text-[12px] font-normal ${mutedText}`}>
                            ± {siteAudit.uncertainty_radius_ugm3.toFixed(1)} µg/m³
                          </span>
                        </div>
                        <div className={`mt-1 text-[11px] ${mutedText}`}>
                          PM2.5 trung bình 72h • P90:{" "}
                          <span className="tabular-nums font-medium">
                            {siteAudit.modeled_pm25_p90_ugm3.toFixed(1)} µg/m³
                          </span>
                        </div>
                      </div>
                      <div className="text-right">
                        <div className="tabular-nums text-[15px] font-semibold">
                          Top {(100 - siteAudit.exposure_percentile).toFixed(0)}%
                        </div>
                        <div className={`text-[10px] ${mutedText}`}>Phơi nhiễm Hà Nội</div>
                      </div>
                    </div>
                  </div>

                  {/* Attribution Split */}
                  <div className={`rounded-[12px] p-3 ${subCard}`}>
                    <div className="flex items-center justify-between text-[11px] font-medium">
                      <span>Phân rã nguồn bụi tại tọa độ</span>
                      <span className={`tabular-nums ${mutedText}`}>
                        Nội đô {siteAudit.attribution_breakdown.local_upwind_pct.toFixed(0)}% / Nền{" "}
                        {siteAudit.attribution_breakdown.regional_background_pct.toFixed(0)}%
                      </span>
                    </div>
                    <div className="mt-2 flex h-2.5 w-full overflow-hidden rounded-full bg-slate-500/15">
                      <div
                        className="h-full bg-gradient-to-r from-orange-500 to-red-500"
                        style={{
                          width: `${Math.min(100, Math.max(4, siteAudit.attribution_breakdown.local_upwind_pct))}%`,
                        }}
                      />
                      <div className="h-full flex-1 bg-sky-500/80" />
                    </div>
                    <div className="mt-2.5 grid grid-cols-2 gap-2 text-[11px]">
                      <div>
                        <div className={mutedText}>Hướng đón bụi chính</div>
                        <div className="mt-0.5 font-medium">
                          {siteAudit.dominant_upwind_sector_vi}
                        </div>
                      </div>
                      <div>
                        <div className={mutedText}>Hướng lấy gió sạch</div>
                        <div className="mt-0.5 font-medium text-emerald-500">
                          {siteAudit.leeward_safe_sector_vi}
                        </div>
                      </div>
                    </div>
                  </div>

                  {/* Wind Regime Exposure */}
                  <div className="grid grid-cols-3 gap-2 text-center tabular-nums">
                    <div className={`rounded-[12px] px-2 py-2.5 ${subCard}`}>
                      <div className={`text-[10px] ${mutedText}`}>Gió Đông Bắc</div>
                      <div className="mt-1 text-[14px] font-semibold">
                        {siteAudit.seasonal_exposure.ne_monsoon_pm25.toFixed(1)}
                      </div>
                      <div className={`text-[10px] ${mutedText}`}>µg/m³</div>
                    </div>
                    <div className={`rounded-[12px] px-2 py-2.5 ${subCard}`}>
                      <div className={`text-[10px] ${mutedText}`}>Gió Đông Nam</div>
                      <div className="mt-1 text-[14px] font-semibold">
                        {siteAudit.seasonal_exposure.se_monsoon_pm25.toFixed(1)}
                      </div>
                      <div className={`text-[10px] ${mutedText}`}>µg/m³</div>
                    </div>
                    <div className={`rounded-[12px] px-2 py-2.5 ${subCard}`}>
                      <div className={`text-[10px] ${mutedText}`}>Nghịch nhiệt</div>
                      <div className="mt-1 text-[14px] font-semibold text-orange-500">
                        {siteAudit.seasonal_exposure.calm_inversion_pm25.toFixed(1)}
                      </div>
                      <div className={`text-[10px] ${mutedText}`}>µg/m³</div>
                    </div>
                  </div>

                  {/* Hourly Profile Mini Chart */}
                  <div className={`rounded-[12px] p-3 ${subCard}`}>
                    <div className="mb-2 flex items-center justify-between text-[11px]">
                      <span className="font-medium">Diễn biến PM2.5 (72h)</span>
                      <span className={mutedText}>Tổng vs. Bụi nền</span>
                    </div>
                    <div className="h-[112px] w-full">
                      <ResponsiveContainer width="100%" height="100%">
                        <AreaChart
                          data={siteAudit.hourly_profile}
                          margin={{ top: 4, right: 4, left: -24, bottom: 0 }}
                        >
                          <CartesianGrid stroke={gridStroke} strokeDasharray="3 3" vertical={false} />
                          <XAxis
                            dataKey="ts_local_ict"
                            tick={{ fill: axisColor, fontSize: 9 }}
                            tickFormatter={(v: string) => v.slice(6, 11)}
                            interval="preserveStartEnd"
                            minTickGap={26}
                          />
                          <YAxis tick={{ fill: axisColor, fontSize: 9 }} />
                          <Tooltip
                            contentStyle={{
                              backgroundColor: darkMode ? "#18181b" : "#ffffff",
                              borderRadius: 10,
                              border: `1px solid ${gridStroke}`,
                              fontSize: 11,
                            }}
                          />
                          <Area
                            type="monotone"
                            dataKey="pm25_total_ugm3"
                            name="Tổng PM2.5"
                            stroke="#FF453A"
                            fill="#FF453A"
                            fillOpacity={0.18}
                            strokeWidth={1.8}
                            isAnimationActive={false}
                          />
                          <Area
                            type="monotone"
                            dataKey="pm25_bg_ugm3"
                            name="Bụi nền biên"
                            stroke="#38BDF8"
                            fill="#38BDF8"
                            fillOpacity={0.12}
                            strokeWidth={1.4}
                            isAnimationActive={false}
                          />
                        </AreaChart>
                      </ResponsiveContainer>
                    </div>
                  </div>

                  {/* Architectural & Urban Mitigation Advice */}
                  <div className={`rounded-[12px] p-3 ${subCard}`}>
                    <div className="mb-2 flex items-center gap-1.5 text-[12px] font-semibold">
                      <Sparkles className="h-3.5 w-3.5 text-[#007AFF]" />
                      <span>Khuyến nghị thiết kế & giảm phơi nhiễm</span>
                    </div>
                    <ul className="space-y-2 text-[11.5px] leading-relaxed">
                      {siteAudit.mitigation_recommendations.map((rec, i) => (
                        <li key={i} className="flex items-start gap-2">
                          <span className="mt-1.5 h-1.5 w-1.5 shrink-0 rounded-full bg-[#007AFF]" />
                          <span className={darkMode ? "text-zinc-200" : "text-slate-700"}>{rec}</span>
                        </li>
                      ))}
                    </ul>
                  </div>
                </>
              )}
            </motion.div>
          ) : showSensors ? (
            <motion.div
              key="sensors-panel"
              initial={{ opacity: 0, x: 10 }}
              animate={{ opacity: 1, x: 0 }}
              exit={{ opacity: 0, x: -10 }}
              transition={{ duration: 0.2 }}
              className="space-y-3"
              data-qa="sensors-inspector"
            >
              {/* Budget Slider K = 1..10 */}
              <div className={`rounded-[14px] p-3.5 ${subCard}`}>
                <div className="flex items-center justify-between">
                  <span className="text-[12px] font-medium">Số cảm biến bổ sung (K)</span>
                  <span
                    data-qa="sensor-k-value"
                    className="tabular-nums rounded-full bg-emerald-500/15 px-2.5 py-0.5 text-[13px] font-semibold text-emerald-500"
                  >
                    {sensorBudgetK} trạm
                  </span>
                </div>
                <input
                  type="range"
                  data-qa="sensor-k-slider"
                  min={1}
                  max={10}
                  value={sensorBudgetK}
                  onChange={(e) => onSensorBudgetChange(Number(e.target.value))}
                  aria-label="Số cảm biến mới tối ưu"
                  className="apple-slider mt-3 w-full"
                  style={{
                    background: darkMode ? "rgba(255,255,255,0.16)" : "rgba(15,23,42,0.12)",
                  }}
                />
                <div className="mt-2.5 flex items-center justify-between text-[11px]">
                  <label className="flex cursor-pointer items-center gap-2">
                    <input
                      type="checkbox"
                      checked={excludeWater}
                      onChange={(e) => onToggleExcludeWater(e.target.checked)}
                      className="accent-emerald-500"
                    />
                    <span className={mutedText}>Loại trừ sông Hồng & hồ Tây</span>
                  </label>
                  {sensorsLoading && <span className="text-emerald-500">Đang tính...</span>}
                </div>
              </div>

              {sensors && (
                <>
                  {/* KPI Pair */}
                  <div className="grid grid-cols-2 gap-2 tabular-nums">
                    <div className={`rounded-[12px] p-3 ${subCard}`}>
                      <div className={`text-[11px] ${mutedText}`}>Giảm bất định toàn lưới</div>
                      <div className="mt-1 text-[22px] font-semibold text-emerald-500">
                        -{sensors.total_uncertainty_reduction_pct.toFixed(2)}%
                      </div>
                      <div className={`text-[10px] ${mutedText}`}>
                        Trên {sensors.n_candidates_evaluated} ô ứng viên
                      </div>
                    </div>
                    <div className={`rounded-[12px] p-3 ${subCard}`}>
                      <div className={`text-[11px] ${mutedText}`}>Độ lợi Fisher (log-det)</div>
                      <div className="mt-1 text-[22px] font-semibold">
                        +
                        {(
                          sensors.fisher_gain_curve[sensors.fisher_gain_curve.length - 1]
                            ?.cumulative_logdet_gain ?? 0
                        ).toFixed(1)}
                      </div>
                      <div className={`text-[10px] ${mutedText}`}>
                        {sensors.n_wind_regimes} hướng gió đại diện
                      </div>
                    </div>
                  </div>

                  {/* Fisher Gain Curve */}
                  <div className={`rounded-[12px] p-3 ${subCard}`}>
                    <div className="mb-2 flex items-center justify-between gap-2 text-[11px]">
                      <span className="font-medium">Đường cong Fisher (Submodular)</span>
                      <span className={`whitespace-nowrap ${mutedText}`}>Giảm bất định (%)</span>
                    </div>
                    <div className="h-[118px] w-full">
                      <ResponsiveContainer width="100%" height="100%">
                        <LineChart
                          data={sensors.fisher_gain_curve}
                          margin={{ top: 6, right: 8, left: -24, bottom: 0 }}
                        >
                          <CartesianGrid stroke={gridStroke} strokeDasharray="3 3" vertical={false} />
                          <XAxis dataKey="k" tick={{ fill: axisColor, fontSize: 10 }} />
                          <YAxis tick={{ fill: axisColor, fontSize: 10 }} />
                          <Tooltip
                            contentStyle={{
                              backgroundColor: darkMode ? "#18181b" : "#ffffff",
                              borderRadius: 10,
                              border: `1px solid ${gridStroke}`,
                              fontSize: 11,
                            }}
                          />
                          <Line
                            type="monotone"
                            dataKey="uncertainty_reduction_pct"
                            name="Giảm bất định (%)"
                            stroke="#10B981"
                            strokeWidth={2.2}
                            dot={{ r: 3, fill: "#10B981" }}
                            isAnimationActive={false}
                          />
                        </LineChart>
                      </ResponsiveContainer>
                    </div>
                  </div>

                  {/* Recommended Coordinates List */}
                  <div className="space-y-1.5">
                    <div className={`px-0.5 text-[11px] font-medium ${mutedText}`}>
                      Tọa độ đề xuất ưu tiên (nhấp để thẩm định)
                    </div>
                    {sensors.recommendations.map((rec) => (
                      <button
                        key={rec.rank}
                        type="button"
                        onClick={() => onFocusCoordinate(rec.lat, rec.lon, true)}
                        className={`flex w-full items-center justify-between rounded-[12px] px-3 py-2 text-left transition-colors ${subCard} ${
                          darkMode ? "hover:bg-white/[0.09]" : "hover:bg-slate-900/[0.06]"
                        }`}
                      >
                        <div className="flex min-w-0 items-center gap-2.5">
                          <span className="flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-emerald-500 text-[11px] font-bold text-white tabular-nums">
                            {rec.rank}
                          </span>
                          <div className="min-w-0">
                            <div className="truncate text-[12.5px] font-semibold">
                              {rec.district}
                            </div>
                            <div className={`tabular-nums text-[10.5px] ${mutedText}`}>
                              {rec.lat.toFixed(4)}°N, {rec.lon.toFixed(4)}°E
                            </div>
                          </div>
                        </div>
                        <div className="shrink-0 text-right tabular-nums">
                          <div className="text-[11.5px] font-semibold text-emerald-500">
                            +{rec.marginal_fisher_gain.toFixed(2)}
                          </div>
                          <div className={`text-[10px] ${mutedText}`}>
                            -{rec.cumulative_uncertainty_reduction_pct.toFixed(2)}%
                          </div>
                        </div>
                      </button>
                    ))}
                  </div>
                </>
              )}
            </motion.div>
          ) : (
            <motion.div
              key="overview-panel"
              initial={{ opacity: 0, x: -10 }}
              animate={{ opacity: 1, x: 0 }}
              exit={{ opacity: 0, x: 10 }}
              transition={{ duration: 0.2 }}
              className="space-y-3"
              data-qa="overview-inspector"
            >
              {/* Local vs Regional Split */}
              <div className={`rounded-[14px] p-3.5 ${subCard}`}>
                <div className="flex items-center justify-between gap-2 text-[12px] font-medium">
                  <span>Phân tách nguồn bụi (72h)</span>
                  <span
                    className={`shrink-0 rounded-full px-2 py-0.5 tabular-nums text-[10.5px] ${
                      darkMode ? "bg-white/8 text-zinc-300" : "bg-slate-900/6 text-slate-600"
                    }`}
                  >
                    RMSE {inversion ? inversion.rmse_fit_ugm3.toFixed(1) : "--"} µg/m³
                  </span>
                </div>
                <div className="mt-2.5 grid grid-cols-2 gap-2 tabular-nums">
                  <div>
                    <div className="text-[22px] font-semibold text-orange-500 leading-tight">
                      {inversion ? `${inversion.local_share_pct.toFixed(1)}%` : "--"}
                    </div>
                    <div className={`text-[11px] ${mutedText}`}>Phát thải nội đô</div>
                  </div>
                  <div className="text-right">
                    <div className="text-[22px] font-semibold text-sky-500 leading-tight">
                      {inversion ? `${inversion.background_share_pct.toFixed(1)}%` : "--"}
                    </div>
                    <div className={`text-[11px] ${mutedText}`}>Bụi nền ngoài biên</div>
                  </div>
                </div>
                <div className="mt-2.5 flex h-2 w-full overflow-hidden rounded-full bg-slate-500/15">
                  <div
                    className="h-full bg-gradient-to-r from-orange-500 to-red-500"
                    style={{ width: `${inversion?.local_share_pct ?? 20}%` }}
                  />
                  <div className="h-full flex-1 bg-sky-500" />
                </div>
              </div>

              {/* Current Meteorology & PBLH */}
              <div className="grid grid-cols-2 gap-2 tabular-nums">
                <div className={`rounded-[12px] p-3 ${subCard}`}>
                  <div className={`flex items-center gap-1 text-[11px] ${mutedText}`}>
                    <Compass className="h-3.5 w-3.5 text-sky-500" />
                    <span>Gió bề mặt 10m</span>
                  </div>
                  <div className="mt-1.5 flex items-center justify-between">
                    <div>
                      <div className="text-[18px] font-semibold leading-tight">
                        {hourlyState ? `${hourlyState.wind_speed_ms.toFixed(1)} m/s` : "--"}
                      </div>
                      <div className={`text-[10.5px] ${mutedText}`}>
                        {hourlyState
                          ? `Từ ${hourlyState.wind_compass_vi} (${Math.round(hourlyState.wind_direction_deg)}°)`
                          : "--"}
                      </div>
                    </div>
                    <span
                      className={`flex h-8 w-8 items-center justify-center rounded-full ${
                        darkMode ? "bg-white/8" : "bg-sky-500/10"
                      }`}
                    >
                      <ArrowUp
                        className="h-4 w-4 text-sky-500 transition-transform duration-200"
                        strokeWidth={2.4}
                        style={{ transform: `rotate(${flowAngleDeg}deg)` }}
                      />
                    </span>
                  </div>
                </div>

                <div className={`rounded-[12px] p-3 ${subCard}`}>
                  <div className={`flex items-center gap-1 text-[11px] ${mutedText}`}>
                    <ShieldAlert className="h-3.5 w-3.5 text-amber-500" />
                    <span>Lớp biên PBLH</span>
                  </div>
                  <div className="mt-1.5">
                    <div className="text-[18px] font-semibold leading-tight">
                      {hourlyState ? `${Math.round(hourlyState.pblh_m)} m` : "--"}
                    </div>
                    <div className={`text-[10.5px] ${mutedText}`}>
                      {hourlyState
                        ? hourlyState.pblh_m < 350
                          ? "Nghịch nhiệt nén bụi"
                          : hourlyState.pblh_m < 750
                            ? "Xáo trộn trung bình"
                            : "Phân tán đối lưu tốt"
                        : "--"}
                    </div>
                  </div>
                </div>
              </div>

              {/* Hourly PM2.5 Snapshot */}
              {hourlyState && (
                <div className={`grid grid-cols-3 gap-2 rounded-[12px] p-2.5 text-center tabular-nums ${subCard}`}>
                  <div>
                    <div className={`text-[10px] ${mutedText}`}>PM2.5 TB</div>
                    <div className="mt-0.5 text-[14px] font-semibold">
                      {hourlyState.pm25_stats.mean.toFixed(1)}
                    </div>
                  </div>
                  <div>
                    <div className={`text-[10px] ${mutedText}`}>Đỉnh P90</div>
                    <div className="mt-0.5 text-[14px] font-semibold text-orange-500">
                      {hourlyState.pm25_stats.p90.toFixed(1)}
                    </div>
                  </div>
                  <div>
                    <div className={`text-[10px] ${mutedText}`}>Nền biên C_bg</div>
                    <div className="mt-0.5 text-[14px] font-semibold text-sky-500">
                      {hourlyState.c_bg_ugm3.toFixed(1)}
                    </div>
                  </div>
                </div>
              )}

              {/* Top 3 Detected Emission Hotspots */}
              <div className="space-y-1.5">
                <div className={`flex items-center justify-between px-0.5 text-[11px] font-medium ${mutedText}`}>
                  <span>Top 3 điểm nóng phát thải S(x,y)</span>
                  <span>µg·m⁻²·s⁻¹</span>
                </div>
                {(inversion?.hotspots.slice(0, 3) ?? []).map((hs) => (
                  <button
                    key={hs.rank}
                    type="button"
                    data-qa={`hotspot-${hs.rank}`}
                    onClick={() => onFocusCoordinate(hs.lat, hs.lon, true)}
                    className={`flex w-full items-center justify-between gap-2 rounded-[12px] px-3 py-2.5 text-left transition-colors ${subCard} ${
                      darkMode ? "hover:bg-white/[0.09]" : "hover:bg-slate-900/[0.06]"
                    }`}
                  >
                    <div className="flex min-w-0 items-center gap-2.5">
                      <span className="flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-red-500/15 text-red-500">
                        <Flame className="h-3.5 w-3.5" />
                      </span>
                      <div className="min-w-0">
                        <div className="truncate text-[12.5px] font-semibold">
                          #{hs.rank} {hs.district}
                        </div>
                        <div className={`truncate text-[10.5px] ${mutedText}`}>
                          {hs.corridor_label}
                        </div>
                      </div>
                    </div>
                    <div className="shrink-0 text-right tabular-nums">
                      <div className="text-[12.5px] font-semibold text-orange-500">
                        {hs.flux_ug_m2_s.toFixed(2)}
                      </div>
                      <div className={`text-[10px] ${mutedText}`}>{hs.share_of_total_pct.toFixed(1)}%</div>
                    </div>
                  </button>
                ))}
              </div>

              {/* Site Audit Hint + Honest Scientific Data Provenance */}
              <div className={`space-y-1.5 rounded-[12px] p-2.5 text-[11px] leading-snug ${subCard}`}>
                <div className="flex items-start gap-2">
                  <Info className="mt-0.5 h-3.5 w-3.5 shrink-0 text-[#007AFF]" />
                  <div className={mutedText}>
                    Nhấp vào bất kỳ vị trí nào trên bản đồ Hà Nội để mở{" "}
                    <span className={darkMode ? "font-medium text-zinc-200" : "font-medium text-slate-800"}>
                      Thẩm định tọa độ theo hướng gió
                    </span>
                    .
                  </div>
                </div>
                {health && (
                  <div
                    className={`border-t pt-1.5 text-[10px] ${mutedText} ${
                      darkMode ? "border-white/[0.06]" : "border-slate-900/[0.06]"
                    }`}
                  >
                    Nguồn: {health.data_source_label_vi}
                  </div>
                )}
              </div>
            </motion.div>
          )}
        </AnimatePresence>
      </div>
    </aside>
  );
}
