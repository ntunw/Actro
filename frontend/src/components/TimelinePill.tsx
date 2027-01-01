import { Navigation, Pause, Play } from "lucide-react";
import type { HourlyStateResponse, ViewMode } from "../types/api";

interface TimelinePillProps {
  mode: ViewMode;
  darkMode: boolean;
  inspectorOpen: boolean;
  hourIndex: number;
  nHours: number;
  isPlaying: boolean;
  hourlyState: HourlyStateResponse | null;
  onTogglePlay: () => void;
  onScrubHour: (hour: number) => void;
}

export function TimelinePill({
  mode,
  darkMode,
  inspectorOpen,
  hourIndex,
  nHours,
  isPlaying,
  hourlyState,
  onTogglePlay,
  onScrubHour,
}: TimelinePillProps) {
  const maxHour = Math.max(0, nHours - 1);
  // Rotate wind flow arrow along physical (u, v) blowing TOWARD direction
  const flowAngleDeg = hourlyState
    ? (Math.atan2(hourlyState.wind_u_ms, hourlyState.wind_v_ms) * 180) / Math.PI
    : 225;

  const legend =
    mode === "pm25"
      ? {
          title: "PM2.5 (µg/m³)",
          gradient: "linear-gradient(90deg, #34C759 0%, #FFCC00 32%, #FF9F0A 56%, #FF453A 78%, #AF52DE 100%)",
          low: "10",
          high: "115+",
        }
      : mode === "sensors"
        ? {
            title: "Bất định hậu nghiệm",
            gradient: "linear-gradient(90deg, #10B981 0%, #3B82F6 48%, #6366F1 76%, #A855F7 100%)",
            low: "Thấp",
            high: "Vùng mù",
          }
        : {
            title: "Nguồn thải S(x,y)",
            gradient: "linear-gradient(90deg, #FFEDD5 0%, #FDBA74 28%, #F97316 58%, #EF4444 80%, #9333EA 100%)",
            low: "0",
            high: "Cao",
          };

  return (
    <div
      className={`pointer-events-none fixed bottom-4 left-4 z-20 flex justify-center transition-all duration-300 ${
        inspectorOpen ? "right-[388px]" : "right-4"
      }`}
    >
      <div
        data-qa="timeline-pill"
        className={`pointer-events-auto flex w-full max-w-[760px] items-center gap-3 rounded-full px-4 py-2.5 ${
          darkMode ? "glass-dark text-zinc-100" : "glass-light text-slate-900"
        }`}
      >
        {/* Play / Pause */}
        <button
          type="button"
          data-qa="timeline-play"
          onClick={onTogglePlay}
          aria-label={isPlaying ? "Tạm dừng dòng thời gian" : "Phát dòng thời gian"}
          className={`flex h-8 w-8 shrink-0 items-center justify-center rounded-full transition-colors ${
            darkMode
              ? "bg-white/14 text-white hover:bg-white/22"
              : "bg-slate-900 text-white hover:bg-slate-800"
          }`}
        >
          {isPlaying ? <Pause className="h-3.5 w-3.5" /> : <Play className="ml-0.5 h-3.5 w-3.5" />}
        </button>

        {/* Timestamp + Slider */}
        <div className="flex min-w-0 flex-1 flex-col gap-1">
          <div className="flex items-center justify-between gap-2 text-[11px]">
            <span className="tabular-nums font-semibold whitespace-nowrap">
              {hourlyState ? hourlyState.ts_local_ict : "Đang tải..."}
            </span>
            <span
              className={`tabular-nums whitespace-nowrap ${
                darkMode ? "text-zinc-400" : "text-slate-500"
              }`}
            >
              Giờ {hourIndex + 1}/{Math.max(1, nHours)}
            </span>
          </div>
          <input
            type="range"
            data-qa="timeline-slider"
            min={0}
            max={maxHour}
            value={Math.min(hourIndex, maxHour)}
            onChange={(e) => onScrubHour(Number(e.target.value))}
            aria-label="Chọn khung giờ"
            className="apple-slider w-full"
            style={{
              background: darkMode ? "rgba(255,255,255,0.16)" : "rgba(15,23,42,0.12)",
            }}
          />
        </div>

        {/* Divider */}
        <span
          className={`h-7 w-px shrink-0 ${darkMode ? "bg-white/12" : "bg-slate-900/10"}`}
          aria-hidden="true"
        />

        {/* Wind & PBLH compact telemetry */}
        <div className="flex shrink-0 items-center gap-3 text-[11px] tabular-nums">
          <div className="flex items-center gap-1.5" title="Hướng gió thổi & vận tốc tại 10m">
            <span
              className={`flex h-6 w-6 items-center justify-center rounded-full ${
                darkMode ? "bg-white/10 text-sky-400" : "bg-sky-500/12 text-sky-600"
              }`}
            >
              <Navigation
                className="h-3.5 w-3.5 transition-transform duration-200"
                style={{ transform: `rotate(${flowAngleDeg}deg)` }}
              />
            </span>
            <div className="leading-tight whitespace-nowrap">
              <div className="font-semibold">
                {hourlyState ? `${hourlyState.wind_speed_ms.toFixed(1)} m/s` : "--"}
              </div>
              <div className={darkMode ? "text-zinc-400" : "text-slate-500"}>
                {hourlyState ? `Gió ${hourlyState.wind_compass_vi}` : "--"}
              </div>
            </div>
          </div>

          <div className="hidden leading-tight whitespace-nowrap sm:block" title="Chiều cao lớp biên khí quyển (PBLH)">
            <div className="font-semibold">
              {hourlyState ? `${Math.round(hourlyState.pblh_m)} m` : "--"}
            </div>
            <div className={darkMode ? "text-zinc-400" : "text-slate-500"}>PBLH</div>
          </div>
        </div>

        {/* Divider */}
        <span
          className={`hidden h-7 w-px shrink-0 md:block ${darkMode ? "bg-white/12" : "bg-slate-900/10"}`}
          aria-hidden="true"
        />

        {/* Clean Color Legend */}
        <div className="hidden w-[112px] shrink-0 flex-col gap-1 md:flex">
          <div className="flex items-center justify-between text-[10px] leading-none">
            <span className={darkMode ? "text-zinc-400" : "text-slate-500"}>{legend.low}</span>
            <span className="font-medium whitespace-nowrap">{legend.title}</span>
            <span className={darkMode ? "text-zinc-400" : "text-slate-500"}>{legend.high}</span>
          </div>
          <div className="h-2 w-full rounded-full" style={{ background: legend.gradient }} />
        </div>
      </div>
    </div>
  );
}
