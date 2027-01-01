import { useCallback, useEffect, useRef, useState } from "react";
import { AnimatePresence, motion } from "framer-motion";
import { AlertCircle, X } from "lucide-react";

import { HanoiMap } from "./components/HanoiMap";
import { InspectorSheet } from "./components/InspectorSheet";
import { TimelinePill } from "./components/TimelinePill";
import { TopBar } from "./components/TopBar";
import { ValidationModal } from "./components/ValidationModal";
import {
  ApiError,
  fetchHealth,
  fetchHourlyState,
  fetchInversion,
  fetchOptimizeSensors,
  fetchSiteAudit,
  fetchValidationBenchmark,
} from "./lib/api";
import type {
  HealthResponse,
  HourlyStateResponse,
  InversionResponse,
  SensorOptimizeResponse,
  SiteAuditResponse,
  ValidationBenchmarkResponse,
  ViewMode,
} from "./types/api";

export function App() {
  const [mode, setMode] = useState<ViewMode>("inversion");
  const [prevMapMode, setPrevMapMode] = useState<Exclude<ViewMode, "validation">>("inversion");
  const [darkMode, setDarkMode] = useState(false);
  const [inspectorOpen, setInspectorOpen] = useState(true);

  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [inversion, setInversion] = useState<InversionResponse | null>(null);
  const [hourlyState, setHourlyState] = useState<HourlyStateResponse | null>(null);
  const [sensors, setSensors] = useState<SensorOptimizeResponse | null>(null);
  const [benchmark, setBenchmark] = useState<ValidationBenchmarkResponse | null>(null);

  const [hourIndex, setHourIndex] = useState(6);
  const [isPlaying, setIsPlaying] = useState(false);

  const [sensorBudgetK, setSensorBudgetK] = useState(5);
  const [excludeWater, setExcludeWater] = useState(true);
  const [sensorsLoading, setSensorsLoading] = useState(false);

  const [selectedSite, setSelectedSite] = useState<{ lat: number; lon: number } | null>(null);
  const [siteAudit, setSiteAudit] = useState<SiteAuditResponse | null>(null);
  const [siteAuditLoading, setSiteAuditLoading] = useState(false);
  const [flyToTarget, setFlyToTarget] = useState<{ lat: number; lon: number; nonce: number } | null>(
    null,
  );

  const [toastError, setToastError] = useState<string | null>(null);
  const [bootLoading, setBootLoading] = useState(true);

  // Request cancellation controllers preventing stale responses during rapid scrubbing/clicking
  const stateAbortRef = useRef<AbortController | null>(null);
  const auditAbortRef = useRef<AbortController | null>(null);
  const sensorAbortRef = useRef<AbortController | null>(null);
  const stateCacheRef = useRef<Map<number, HourlyStateResponse>>(new Map());

  // Sync Tailwind dark class on root html element
  useEffect(() => {
    document.documentElement.classList.toggle("dark", darkMode);
  }, [darkMode]);

  // Initial bootstrap: health + inversion + evening rush hour 6 + default sensors + validation benchmark
  useEffect(() => {
    const controller = new AbortController();
    let mounted = true;

    async function bootstrap() {
      try {
        const [h, inv, stInit, sens, bench] = await Promise.all([
          fetchHealth(controller.signal),
          fetchInversion(controller.signal),
          fetchHourlyState(6, controller.signal),
          fetchOptimizeSensors(5, true, controller.signal),
          fetchValidationBenchmark(controller.signal),
        ]);
        if (!mounted) return;
        setHealth(h);
        setInversion(inv);
        stateCacheRef.current.set(6, stInit);
        setHourlyState(stInit);
        setSensors(sens);
        setBenchmark(bench);
        setBootLoading(false);
      } catch (err) {
        if ((err as Error).name === "AbortError") return;
        if (mounted) {
          setToastError(
            err instanceof ApiError
              ? err.message
              : "Không thể kết nối máy chủ tính toán Inverse PDE.",
          );
          setBootLoading(false);
        }
      }
    }

    void bootstrap();
    return () => {
      mounted = false;
      controller.abort();
    };
  }, []);

  // Fetch hourly state with AbortController + client cache
  useEffect(() => {
    const cached = stateCacheRef.current.get(hourIndex);
    if (cached) {
      setHourlyState(cached);
      return;
    }

    stateAbortRef.current?.abort();
    const controller = new AbortController();
    stateAbortRef.current = controller;

    fetchHourlyState(hourIndex, controller.signal)
      .then((res) => {
        stateCacheRef.current.set(hourIndex, res);
        setHourlyState(res);
      })
      .catch((err: unknown) => {
        if ((err as Error).name === "AbortError") return;
        setToastError(err instanceof ApiError ? err.message : "Lỗi nạp dữ liệu khung giờ.");
      });

    return () => controller.abort();
  }, [hourIndex]);

  // Playback timer
  const nHours = health?.n_hours ?? hourlyState?.n_hours ?? 72;
  useEffect(() => {
    if (!isPlaying || nHours <= 1) return;
    const id = window.setInterval(() => {
      setHourIndex((prev) => (prev + 1) % nHours);
    }, 650);
    return () => window.clearInterval(id);
  }, [isPlaying, nHours]);

  // Re-optimize sensors live when K or excludeWater changes
  const isFirstSensorRender = useRef(true);
  useEffect(() => {
    if (isFirstSensorRender.current) {
      isFirstSensorRender.current = false;
      return;
    }
    sensorAbortRef.current?.abort();
    const controller = new AbortController();
    sensorAbortRef.current = controller;
    setSensorsLoading(true);

    fetchOptimizeSensors(sensorBudgetK, excludeWater, controller.signal)
      .then((res) => {
        setSensors(res);
        setSensorsLoading(false);
      })
      .catch((err: unknown) => {
        if ((err as Error).name === "AbortError") return;
        setSensorsLoading(false);
        setToastError(err instanceof ApiError ? err.message : "Lỗi tối ưu mạng cảm biến.");
      });

    return () => controller.abort();
  }, [sensorBudgetK, excludeWater]);

  const handleModeChange = useCallback(
    (nextMode: ViewMode) => {
      if (nextMode !== "validation") {
        setPrevMapMode(nextMode);
      }
      setMode(nextMode);
      if (nextMode === "sensors") {
        setSelectedSite(null);
        setSiteAudit(null);
        setInspectorOpen(true);
      }
    },
    [],
  );

  const runSiteAudit = useCallback(
    (lat: number, lon: number, hIdx: number) => {
      const bbox = health?.grid.bbox;
      if (
        bbox &&
        (lat < bbox.lat_min || lat > bbox.lat_max || lon < bbox.lon_min || lon > bbox.lon_max)
      ) {
        setToastError(
          `Tọa độ (${lat.toFixed(4)}°N, ${lon.toFixed(4)}°E) nằm ngoài vùng mô phỏng Hà Nội (${bbox.lat_min}–${bbox.lat_max}°N, ${bbox.lon_min}–${bbox.lon_max}°E).`,
        );
        return;
      }

      setToastError(null);
      setSelectedSite({ lat, lon });
      setInspectorOpen(true);
      setSiteAuditLoading(true);

      auditAbortRef.current?.abort();
      const controller = new AbortController();
      auditAbortRef.current = controller;

      fetchSiteAudit(lat, lon, hIdx, controller.signal)
        .then((res) => {
          setSiteAudit(res);
          setSiteAuditLoading(false);
        })
        .catch((err: unknown) => {
          if ((err as Error).name === "AbortError") return;
          setSiteAuditLoading(false);
          setSelectedSite(null);
          setSiteAudit(null);
          setToastError(err instanceof ApiError ? err.message : "Lỗi thẩm định tọa độ.");
        });
    },
    [health],
  );

  const handleMapClick = useCallback(
    (lat: number, lon: number) => {
      runSiteAudit(lat, lon, hourIndex);
    },
    [runSiteAudit, hourIndex],
  );

  const handleFocusCoordinate = useCallback(
    (lat: number, lon: number, triggerAudit = false) => {
      setFlyToTarget({ lat, lon, nonce: Date.now() });
      if (triggerAudit) {
        runSiteAudit(lat, lon, hourIndex);
      }
    },
    [runSiteAudit, hourIndex],
  );

  const handleClearSiteAudit = useCallback(() => {
    auditAbortRef.current?.abort();
    setSelectedSite(null);
    setSiteAudit(null);
    setSiteAuditLoading(false);
  }, []);

  // Auto-dismiss transient toast notifications after 5s
  useEffect(() => {
    if (!toastError) return;
    const id = window.setTimeout(() => setToastError(null), 5000);
    return () => window.clearTimeout(id);
  }, [toastError]);

  return (
    <div className={`relative h-screen w-screen overflow-hidden ${darkMode ? "bg-zinc-950" : "bg-slate-100"}`}>
      {/* Full-bleed interactive 2D MapLibre GL + Deck.gl Canvas */}
      <HanoiMap
        mode={mode}
        darkMode={darkMode}
        inversion={inversion}
        hourlyState={hourlyState}
        sensors={sensors}
        selectedSite={selectedSite}
        siteAudit={siteAudit}
        flyToTarget={flyToTarget}
        onMapClick={handleMapClick}
      />

      {/* Top Floating Segmented Control + Provenance + Light/Dark */}
      <TopBar
        mode={mode}
        onModeChange={handleModeChange}
        darkMode={darkMode}
        onToggleDarkMode={() => setDarkMode((d) => !d)}
        dataSource={health?.data_source ?? null}
        dataSourceLabel={health?.data_source_label_vi ?? null}
      />

      {/* Right Floating Collapsible Inspector Sheet */}
      <InspectorSheet
        mode={mode}
        darkMode={darkMode}
        open={inspectorOpen}
        onToggleOpen={() => setInspectorOpen((o) => !o)}
        health={health}
        inversion={inversion}
        hourlyState={hourlyState}
        sensors={sensors}
        sensorBudgetK={sensorBudgetK}
        excludeWater={excludeWater}
        sensorsLoading={sensorsLoading}
        siteAudit={siteAudit}
        siteAuditLoading={siteAuditLoading}
        onClearSiteAudit={handleClearSiteAudit}
        onSensorBudgetChange={setSensorBudgetK}
        onToggleExcludeWater={setExcludeWater}
        onFocusCoordinate={handleFocusCoordinate}
      />

      {/* Bottom Floating Timeline Scrubber Pill */}
      <TimelinePill
        mode={mode === "validation" ? prevMapMode : mode}
        darkMode={darkMode}
        inspectorOpen={inspectorOpen}
        hourIndex={hourIndex}
        nHours={nHours}
        isPlaying={isPlaying}
        hourlyState={hourlyState}
        onTogglePlay={() => setIsPlaying((p) => !p)}
        onScrubHour={(h) => {
          setIsPlaying(false);
          setHourIndex(h);
        }}
      />

      {/* Validation Modal Sheet */}
      <AnimatePresence>
        {mode === "validation" && (
          <ValidationModal
            darkMode={darkMode}
            benchmark={benchmark}
            onClose={() => setMode(prevMapMode)}
          />
        )}
      </AnimatePresence>

      {/* Initial Loading Indicator */}
      <AnimatePresence>
        {bootLoading && (
          <motion.div
            initial={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            className="pointer-events-none fixed inset-0 z-30 flex items-center justify-center bg-slate-900/15 backdrop-blur-[2px]"
          >
            <div
              className={`rounded-[16px] px-5 py-3 text-[13px] font-medium ${
                darkMode ? "glass-dark text-zinc-100" : "glass-light text-slate-900"
              }`}
            >
              Đang nạp trường vật lý Inverse PDE Hà Nội...
            </div>
          </motion.div>
        )}
      </AnimatePresence>

      {/* Graceful Vietnamese Toast Notification */}
      <AnimatePresence>
        {toastError && (
          <motion.div
            data-qa="toast-error"
            initial={{ opacity: 0, y: -12 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: -12 }}
            className={`fixed top-[72px] left-4 z-50 flex max-w-[460px] items-center gap-2.5 rounded-[14px] px-3.5 py-2.5 text-[12.5px] ${
              darkMode ? "glass-dark text-zinc-100" : "glass-light text-slate-900"
            }`}
          >
            <AlertCircle className="h-4 w-4 shrink-0 text-amber-500" />
            <span className="leading-snug">{toastError}</span>
            <button
              type="button"
              onClick={() => setToastError(null)}
              aria-label="Đóng thông báo"
              className="ml-1 shrink-0 rounded-full p-0.5 opacity-70 hover:opacity-100"
            >
              <X className="h-3.5 w-3.5" />
            </button>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}
