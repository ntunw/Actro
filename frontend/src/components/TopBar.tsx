import { motion } from "framer-motion";
import { Activity, Flame, Moon, Radio, ShieldCheck, Sun, Wind } from "lucide-react";
import type { DataSourceFlag, ViewMode } from "../types/api";

interface TopBarProps {
  mode: ViewMode;
  onModeChange: (mode: ViewMode) => void;
  darkMode: boolean;
  onToggleDarkMode: () => void;
  dataSource: DataSourceFlag | null;
  dataSourceLabel: string | null;
}

const MODES: readonly { id: ViewMode; label: string; icon: typeof Flame }[] = [
  { id: "inversion", label: "Nguồn thải", icon: Flame },
  { id: "pm25", label: "Trường bụi PM2.5", icon: Wind },
  { id: "sensors", label: "Tối ưu cảm biến", icon: Radio },
  { id: "validation", label: "Kiểm chứng toán học", icon: ShieldCheck },
];

export function TopBar({
  mode,
  onModeChange,
  darkMode,
  onToggleDarkMode,
  dataSource,
  dataSourceLabel,
}: TopBarProps) {
  const pillLabel =
    dataSource === "real" || dataSource === "cached_real"
      ? "Open-Meteo • OpenAQ • Inverse PDE"
      : "Open-Meteo • Inverse PDE";

  return (
    <header
      data-qa="top-bar"
      className="pointer-events-none fixed top-4 left-4 z-20 flex max-w-[calc(100vw-400px)] flex-wrap items-center gap-2"
    >
      {/* macOS Sequoia Segmented Control */}
      <nav
        aria-label="Chế độ phân tích"
        className={`pointer-events-auto flex items-center gap-0.5 rounded-full p-1 ${
          darkMode ? "glass-dark" : "glass-light"
        }`}
      >
        {MODES.map((item) => {
          const Icon = item.icon;
          const active = mode === item.id;
          return (
            <button
              key={item.id}
              type="button"
              data-qa={`mode-${item.id}`}
              onClick={() => onModeChange(item.id)}
              className={`relative flex shrink-0 items-center gap-1.5 rounded-full px-3 py-1.5 text-[13px] font-medium whitespace-nowrap transition-colors ${
                active
                  ? darkMode
                    ? "text-white"
                    : "text-slate-950"
                  : darkMode
                    ? "text-zinc-400 hover:text-zinc-200"
                    : "text-slate-600 hover:text-slate-900"
              }`}
            >
              {active && (
                <motion.span
                  layoutId="active-mode-pill"
                  transition={{ type: "spring", stiffness: 460, damping: 34 }}
                  className={`absolute inset-0 -z-10 rounded-full ${
                    darkMode
                      ? "bg-white/16 shadow-[0_1px_4px_rgba(0,0,0,0.45)]"
                      : "bg-white shadow-[0_2px_8px_rgba(15,23,42,0.10)]"
                  }`}
                />
              )}
              <Icon className="h-3.5 w-3.5 shrink-0" strokeWidth={2.1} />
              <span>{item.label}</span>
            </button>
          );
        })}
      </nav>

      {/* Honest Data Provenance Pill + Light/Dark Toggle */}
      <div
        className={`pointer-events-auto flex items-center gap-2 rounded-full px-3 py-1.5 text-[12px] ${
          darkMode ? "glass-dark text-zinc-200" : "glass-light text-slate-700"
        }`}
        title={dataSourceLabel ?? "Dữ liệu khí tượng Open-Meteo • Mô hình Inverse PDE"}
      >
        <span className="flex items-center gap-1.5 whitespace-nowrap font-medium">
          <Activity className="h-3.5 w-3.5 text-emerald-500" strokeWidth={2.2} />
          <span>{pillLabel}</span>
        </span>
        <span
          className={`h-3.5 w-px ${darkMode ? "bg-white/15" : "bg-slate-900/12"}`}
          aria-hidden="true"
        />
        <button
          type="button"
          data-qa="theme-toggle"
          onClick={onToggleDarkMode}
          aria-label={darkMode ? "Chuyển sang giao diện sáng" : "Chuyển sang giao diện tối"}
          className={`flex h-6 w-6 items-center justify-center rounded-full transition-colors ${
            darkMode
              ? "text-amber-300 hover:bg-white/10"
              : "text-slate-700 hover:bg-slate-900/8"
          }`}
        >
          {darkMode ? <Sun className="h-3.5 w-3.5" /> : <Moon className="h-3.5 w-3.5" />}
        </button>
      </div>
    </header>
  );
}
