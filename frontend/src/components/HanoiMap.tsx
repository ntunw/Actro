import { useEffect, useMemo, useRef, useState } from "react";
import * as maplibregl from "maplibre-gl";
import maplibreWorkerUrl from "maplibre-gl/dist/maplibre-gl-worker.mjs?url";
import { MapLibreOverlay } from "@deck.gl/maplibre";
import { PathLayer, PolygonLayer, ScatterplotLayer, TextLayer } from "@deck.gl/layers";
import type { Layer } from "@deck.gl/core";

import type {
  HotspotCluster,
  HourlyStateResponse,
  InversionResponse,
  SensorOptimizeResponse,
  SiteAuditResponse,
  StationReading,
  ViewMode,
} from "../types/api";
import { emissionToRgba, pm25ToRgba, uncertaintyToRgba } from "../lib/colors";

maplibregl.setWorkerUrl(maplibreWorkerUrl);

const LIGHT_STYLE = "https://basemaps.cartocdn.com/gl/positron-gl-style/style.json";
const DARK_STYLE = "https://basemaps.cartocdn.com/gl/dark-matter-gl-style/style.json";

function buildFallbackStyle(darkMode: boolean): maplibregl.StyleSpecification {
  return {
    version: 8,
    sources: {},
    layers: [
      {
        id: "background",
        type: "background",
        paint: {
          "background-color": darkMode ? "#111216" : "#eef2f6",
        },
      },
    ],
  };
}

interface CellDatum {
  index: number;
  polygon: [number, number][];
  edgeFactor: number;
}

interface WindArrowPath {
  path: [number, number][];
  speed: number;
}

interface HanoiMapProps {
  mode: ViewMode;
  darkMode: boolean;
  inversion: InversionResponse | null;
  hourlyState: HourlyStateResponse | null;
  sensors: SensorOptimizeResponse | null;
  selectedSite: { lat: number; lon: number } | null;
  siteAudit: SiteAuditResponse | null;
  flyToTarget: { lat: number; lon: number; nonce: number } | null;
  onMapClick: (lat: number, lon: number) => void;
}

export function HanoiMap({
  mode,
  darkMode,
  inversion,
  hourlyState,
  sensors,
  selectedSite,
  siteAudit,
  flyToTarget,
  onMapClick,
}: HanoiMapProps) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<maplibregl.Map | null>(null);
  const overlayRef = useRef<MapLibreOverlay | null>(null);
  const onMapClickRef = useRef(onMapClick);
  const styleRef = useRef<boolean>(darkMode);

  const [windPhase, setWindPhase] = useState(0);
  const [hoverInfo, setHoverInfo] = useState<{
    x: number;
    y: number;
    title: string;
    subtitle: string;
  } | null>(null);

  useEffect(() => {
    onMapClickRef.current = onMapClick;
  }, [onMapClick]);

  // Initialize MapLibre GL + Deck.gl 2D overlay once
  useEffect(() => {
    if (!containerRef.current) return;

    const map = new maplibregl.Map({
      container: containerRef.current,
      style: darkMode ? DARK_STYLE : LIGHT_STYLE,
      center: [105.842, 21.022],
      zoom: 11.1,
      minZoom: 9.5,
      maxZoom: 15.5,
      pitch: 0,
      bearing: 0,
      dragRotate: false,
      pitchWithRotate: false,
      attributionControl: { compact: true },
    });

    let fallbackApplied = false;
    map.on("error", () => {
      // Silently fall back to offline vector canvas if external tile server is unreachable
      if (!fallbackApplied && !map.isStyleLoaded()) {
        fallbackApplied = true;
        try {
          map.setStyle(buildFallbackStyle(styleRef.current));
        } catch {
          // Ignore teardown race
        }
      }
    });

    const overlay = new MapLibreOverlay({
      interleaved: false,
      layers: [],
    });
    map.addControl(overlay as unknown as maplibregl.IControl);

    map.on("click", (evt: maplibregl.MapMouseEvent) => {
      onMapClickRef.current(evt.lngLat.lat, evt.lngLat.lng);
    });

    mapRef.current = map;
    overlayRef.current = overlay;

    return () => {
      try {
        map.removeControl(overlay as unknown as maplibregl.IControl);
      } catch {
        // Ignore cleanup edge case
      }
      overlay.finalize();
      map.remove();
      mapRef.current = null;
      overlayRef.current = null;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // Switch CARTO Positron / Dark Matter cleanly when darkMode toggles
  useEffect(() => {
    if (styleRef.current === darkMode) return;
    styleRef.current = darkMode;
    const map = mapRef.current;
    if (!map) return;
    map.setStyle(darkMode ? DARK_STYLE : LIGHT_STYLE);
  }, [darkMode]);

  // Smooth flyTo when user clicks a hotspot or recommended sensor in Inspector
  useEffect(() => {
    if (!flyToTarget || !mapRef.current) return;
    mapRef.current.flyTo({
      center: [flyToTarget.lon, flyToTarget.lat],
      zoom: Math.max(mapRef.current.getZoom(), 12.1),
      duration: 650,
      essential: true,
    });
  }, [flyToTarget]);

  // Gentle 2D wind drift animation only when viewing PM2.5 flow
  useEffect(() => {
    if (mode !== "pm25") return;
    const timer = window.setInterval(() => {
      setWindPhase((prev) => (prev + 0.08) % 1);
    }, 90);
    return () => window.clearInterval(timer);
  }, [mode]);

  // Precompute static 1,600 polygon cells + soft 2-cell atmospheric edge feather once
  const cellData = useMemo<CellDatum[]>(() => {
    if (!inversion) return [];
    const n = Math.round(Math.sqrt(inversion.cell_polygons.length)) || 40;
    return inversion.cell_polygons.map((polygon, index) => {
      const i = index % n;
      const j = Math.floor(index / n);
      const distEdge = Math.min(i, j, n - 1 - i, n - 1 - j);
      const edgeFactor = distEdge === 0 ? 0.35 : distEdge === 1 ? 0.72 : 1.0;
      return { index, polygon, edgeFactor };
    });
  }, [inversion]);

  // Build Deck.gl 2D layers
  useEffect(() => {
    const overlay = overlayRef.current;
    if (!overlay) return;

    const layers: Layer[] = [];
    const activeMode = mode === "validation" ? "inversion" : mode;

    // 1. Primary 40x40 Physical Field Layer
    if (inversion && cellData.length > 0) {
      if (activeMode === "inversion") {
        const emGrid = inversion.emission_grid;
        const maxFlux = Math.max(inversion.max_flux_ug_m2_s, 0.5);
        layers.push(
          new PolygonLayer<CellDatum>({
            id: "emission-grid-layer",
            data: cellData,
            filled: true,
            stroked: false,
            pickable: false,
            getPolygon: (d) => d.polygon,
            getFillColor: (d) => emissionToRgba(emGrid[d.index] ?? 0, maxFlux, darkMode),
            updateTriggers: {
              getFillColor: [emGrid, maxFlux, darkMode],
            },
          }),
        );
      } else if (activeMode === "pm25" && hourlyState) {
        const pmGrid = hourlyState.pm25_grid;
        layers.push(
          new PolygonLayer<CellDatum>({
            id: "pm25-grid-layer",
            data: cellData,
            filled: true,
            stroked: false,
            pickable: false,
            getPolygon: (d) => d.polygon,
            getFillColor: (d) => pm25ToRgba(pmGrid[d.index] ?? 20, darkMode, d.edgeFactor),
            updateTriggers: {
              getFillColor: [pmGrid, darkMode],
            },
          }),
        );
      } else if (activeMode === "sensors") {
        const uncGrid = sensors?.posterior_uncertainty_grid ?? inversion.uncertainty_grid;
        let minU = Infinity;
        let maxU = -Infinity;
        for (let i = 0; i < uncGrid.length; i++) {
          const val = uncGrid[i];
          if (val < minU) minU = val;
          if (val > maxU) maxU = val;
        }
        layers.push(
          new PolygonLayer<CellDatum>({
            id: "uncertainty-grid-layer",
            data: cellData,
            filled: true,
            stroked: false,
            pickable: false,
            getPolygon: (d) => d.polygon,
            getFillColor: (d) =>
              uncertaintyToRgba(uncGrid[d.index] ?? minU, minU, maxU, darkMode, d.edgeFactor),
            updateTriggers: {
              getFillColor: [uncGrid, minU, maxU, darkMode],
            },
          }),
        );
      }
    }

    // 2. Animated 2D Wind Vector Field (in PM2.5 mode, and subtle context in Inversion mode)
    if (hourlyState && (activeMode === "pm25" || activeMode === "inversion")) {
      const arrowPaths: WindArrowPath[] = [];
      const drift = activeMode === "pm25" ? (windPhase - 0.5) * 0.0045 : 0;
      const cosLat = Math.cos((21.02 * Math.PI) / 180);

      for (const wv of hourlyState.wind_vectors) {
        const speed = Math.max(wv.speed_ms, 0.15);
        const ux = wv.u_ms / speed;
        const vy = wv.v_ms / speed;
        // Scale shaft length smoothly by wind speed (0.004..0.011 deg)
        const len = Math.min(0.011, Math.max(0.0038, speed * 0.0022));
        const dLon = (ux * len) / cosLat;
        const dLat = vy * len;

        const baseLon = wv.lon + (ux * drift) / cosLat;
        const baseLat = wv.lat + vy * drift;
        const startLon = baseLon - 0.45 * dLon;
        const startLat = baseLat - 0.45 * dLat;
        const tipLon = baseLon + 0.55 * dLon;
        const tipLat = baseLat + 0.55 * dLat;

        // Main shaft
        arrowPaths.push({
          path: [
            [startLon, startLat],
            [tipLon, tipLat],
          ],
          speed,
        });

        // Crisp chevron arrowhead
        const headLen = len * 0.34;
        const perpX = -vy;
        const perpY = ux;
        const leftLon = tipLon - ((ux * headLen - perpX * headLen * 0.55) / cosLat);
        const leftLat = tipLat - (vy * headLen - perpY * headLen * 0.55);
        const rightLon = tipLon - ((ux * headLen + perpX * headLen * 0.55) / cosLat);
        const rightLat = tipLat - (vy * headLen + perpY * headLen * 0.55);

        arrowPaths.push({
          path: [
            [leftLon, leftLat],
            [tipLon, tipLat],
            [rightLon, rightLat],
          ],
          speed,
        });
      }

      layers.push(
        new PathLayer<WindArrowPath>({
          id: "wind-vectors-layer",
          data: arrowPaths,
          widthUnits: "pixels",
          getPath: (d) => d.path,
          getWidth: activeMode === "pm25" ? 1.8 : 1.15,
          getColor:
            activeMode === "pm25"
              ? darkMode
                ? [248, 250, 252, 205]
                : [15, 23, 42, 175]
              : darkMode
                ? [226, 232, 240, 82]
                : [51, 65, 85, 70],
          capRounded: true,
          jointRounded: true,
          updateTriggers: {
            getPath: [windPhase, hourlyState.hour_index],
            getColor: [activeMode, darkMode],
          },
        }),
      );
    }

    // 3. Hotspot Rings in Inversion Mode
    if (activeMode === "inversion" && inversion && inversion.hotspots.length > 0) {
      layers.push(
        new ScatterplotLayer<HotspotCluster>({
          id: "hotspot-rings-layer",
          data: inversion.hotspots.slice(0, 4),
          filled: true,
          stroked: true,
          pickable: true,
          radiusUnits: "meters",
          getPosition: (d) => [d.lon, d.lat],
          getRadius: 780,
          getFillColor: [255, 69, 58, 38],
          getLineColor: [255, 69, 58, 230],
          lineWidthMinPixels: 2,
          onHover: (info) => {
            if (info.object) {
              const hs = info.object as HotspotCluster;
              setHoverInfo({
                x: info.x,
                y: info.y,
                title: `Điểm nóng #${hs.rank} • ${hs.district}`,
                subtitle: `${hs.flux_ug_m2_s.toFixed(2)} µg·m⁻²·s⁻¹ • ${hs.corridor_label}`,
              });
            } else {
              setHoverInfo(null);
            }
          },
        }),
      );
    }

    // 4. Existing Hanoi Monitoring Stations
    if (hourlyState) {
      const muted = activeMode === "sensors";
      layers.push(
        new ScatterplotLayer<StationReading>({
          id: "hanoi-stations-layer",
          data: hourlyState.stations,
          filled: true,
          stroked: true,
          pickable: true,
          radiusUnits: "pixels",
          getPosition: (d) => [d.lon, d.lat],
          getRadius: muted ? 4.5 : 5.5,
          getFillColor: (d) =>
            muted
              ? darkMode
                ? [161, 161, 170, 210]
                : [100, 116, 139, 210]
              : pm25ToRgba(d.pm25_ugm3, darkMode).slice(0, 3).concat(245) as [number, number, number, number],
          getLineColor: darkMode ? [24, 24, 27, 245] : [255, 255, 255, 245],
          lineWidthMinPixels: 1.8,
          onHover: (info) => {
            if (info.object) {
              const st = info.object as StationReading;
              setHoverInfo({
                x: info.x,
                y: info.y,
                title: `${st.name} (${st.district})`,
                subtitle: `Đo: ${st.pm25_ugm3.toFixed(1)} µg/m³ • PDE: ${st.modeled_pm25_ugm3.toFixed(1)} µg/m³`,
              });
            } else {
              setHoverInfo(null);
            }
          },
        }),
      );
    }

    // 5. Optimal Fisher Sensor Placements in Sensors Mode
    if (activeMode === "sensors" && sensors && sensors.recommendations.length > 0) {
      layers.push(
        new ScatterplotLayer({
          id: "optimal-sensors-halo",
          data: sensors.recommendations,
          filled: true,
          stroked: true,
          radiusUnits: "meters",
          getPosition: (d) => [d.lon, d.lat],
          getRadius: 1200,
          getFillColor: [16, 185, 129, 36],
          getLineColor: [16, 185, 129, 210],
          lineWidthMinPixels: 1.5,
        }),
        new ScatterplotLayer({
          id: "optimal-sensors-pin",
          data: sensors.recommendations,
          filled: true,
          stroked: true,
          pickable: true,
          radiusUnits: "pixels",
          getPosition: (d) => [d.lon, d.lat],
          getRadius: 11,
          getFillColor: [16, 185, 129, 245],
          getLineColor: [255, 255, 255, 255],
          lineWidthMinPixels: 2.2,
          onHover: (info) => {
            if (info.object) {
              const rec = info.object as {
                rank: number;
                district: string;
                marginal_fisher_gain: number;
                cumulative_uncertainty_reduction_pct: number;
              };
              setHoverInfo({
                x: info.x,
                y: info.y,
                title: `Đề xuất cảm biến #${rec.rank} • ${rec.district}`,
                subtitle: `Fisher gain +${rec.marginal_fisher_gain.toFixed(2)} • Giảm bất định ${rec.cumulative_uncertainty_reduction_pct.toFixed(2)}%`,
              });
            } else {
              setHoverInfo(null);
            }
          },
        }),
        new TextLayer({
          id: "optimal-sensors-rank",
          data: sensors.recommendations,
          getPosition: (d) => [d.lon, d.lat],
          getText: (d) => String(d.rank),
          getSize: 11,
          getColor: [255, 255, 255, 255],
          fontFamily: '-apple-system, BlinkMacSystemFont, "SF Pro Text", sans-serif',
          fontWeight: 700,
          getTextAnchor: "middle",
          getAlignmentBaseline: "center",
        }),
      );
    }

    // 6. Selected Site Pin + Upwind Corridor Ray (Wind-Aware Site Audit)
    if (selectedSite) {
      if (siteAudit) {
        const rad = (siteAudit.dominant_upwind_direction_deg * Math.PI) / 180;
        const cosLat = Math.cos((selectedSite.lat * Math.PI) / 180);
        const rayDistDeg = 0.036; // ~4 km upwind sightline
        const upwindLon = selectedSite.lon + (Math.sin(rad) * rayDistDeg) / cosLat;
        const upwindLat = selectedSite.lat + Math.cos(rad) * rayDistDeg;

        layers.push(
          new PathLayer({
            id: "site-upwind-ray",
            data: [
              {
                path: [
                  [upwindLon, upwindLat],
                  [selectedSite.lon, selectedSite.lat],
                ],
              },
            ],
            widthUnits: "pixels",
            getPath: (d) => d.path,
            getWidth: 3.2,
            getColor: [0, 122, 255, 225],
            capRounded: true,
          }),
        );
      }

      layers.push(
        new ScatterplotLayer({
          id: "selected-site-halo",
          data: [selectedSite],
          filled: true,
          stroked: true,
          radiusUnits: "pixels",
          getPosition: (d) => [d.lon, d.lat],
          getRadius: 15,
          getFillColor: [0, 122, 255, 48],
          getLineColor: [0, 122, 255, 210],
          lineWidthMinPixels: 1.5,
        }),
        new ScatterplotLayer({
          id: "selected-site-dot",
          data: [selectedSite],
          filled: true,
          stroked: true,
          radiusUnits: "pixels",
          getPosition: (d) => [d.lon, d.lat],
          getRadius: 7,
          getFillColor: [0, 122, 255, 255],
          getLineColor: [255, 255, 255, 255],
          lineWidthMinPixels: 2.5,
        }),
      );
    }

    overlay.setProps({ layers });
  }, [mode, darkMode, inversion, hourlyState, sensors, selectedSite, siteAudit, cellData, windPhase]);

  return (
    <div className="relative h-full w-full">
      <div
        ref={containerRef}
        data-qa="hanoi-map"
        className="h-full w-full cursor-crosshair"
        aria-label="Bản đồ chất lượng không khí Hà Nội"
      />
      {hoverInfo && (
        <div
          className={`pointer-events-none fixed z-30 max-w-[280px] rounded-[12px] px-3 py-2 text-xs transition-opacity ${
            darkMode ? "glass-dark text-zinc-100" : "glass-light text-slate-900"
          }`}
          style={{
            left: Math.min(hoverInfo.x + 14, window.innerWidth - 300),
            top: Math.max(76, hoverInfo.y - 44),
          }}
        >
          <div className="font-semibold leading-snug">{hoverInfo.title}</div>
          <div className={`mt-0.5 tabular-nums ${darkMode ? "text-zinc-300" : "text-slate-600"}`}>
            {hoverInfo.subtitle}
          </div>
        </div>
      )}
    </div>
  );
}
