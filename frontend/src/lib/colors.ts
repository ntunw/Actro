export type RGBA = [number, number, number, number];

function lerp(a: number, b: number, t: number): number {
  return Math.round(a + (b - a) * t);
}

function interpolateStops(
  tRaw: number,
  stops: readonly [number, [number, number, number]][],
  alpha: number,
): RGBA {
  const t = Math.max(0, Math.min(1, tRaw));
  for (let i = 0; i < stops.length - 1; i++) {
    const [t0, c0] = stops[i];
    const [t1, c1] = stops[i + 1];
    if (t >= t0 && t <= t1) {
      const f = t1 > t0 ? (t - t0) / (t1 - t0) : 0;
      return [lerp(c0[0], c1[0], f), lerp(c0[1], c1[1], f), lerp(c0[2], c1[2], f), alpha];
    }
  }
  const last = stops[stops.length - 1][1];
  return [last[0], last[1], last[2], alpha];
}

// Restrained Apple Weather Air Quality spectrum (Emerald -> Amber -> Coral -> Deep Violet)
const PM25_STOPS: readonly [number, [number, number, number]][] = [
  [0.0, [52, 199, 89]],   // #34C759 Emerald (Good)
  [0.32, [255, 204, 0]],  // #FFCC00 Warm Yellow (Moderate)
  [0.55, [255, 159, 10]], // #FF9F0A Amber (Sensitive)
  [0.78, [255, 69, 58]],  // #FF453A Coral Red (Unhealthy)
  [1.0, [175, 82, 222]],  // #AF52DE Deep Violet (Very Unhealthy)
];

// Refined perceptually uniform Warm Inferno spectrum for hidden emission flux S(x,y)
const EMISSION_STOPS: readonly [number, [number, number, number]][] = [
  [0.0, [255, 237, 213]], // soft warm ivory
  [0.25, [253, 186, 116]], // apricot
  [0.55, [249, 115, 22]],  // vivid amber-orange
  [0.8, [239, 68, 68]],    // coral-crimson
  [1.0, [147, 51, 234]],   // deep violet peak
];

// Cool Indigo-Cyan spectrum for Fisher Posterior Uncertainty field
const UNCERTAINTY_STOPS: readonly [number, [number, number, number]][] = [
  [0.0, [16, 185, 129]],  // low uncertainty (well observed)
  [0.45, [59, 130, 246]], // moderate uncertainty
  [0.75, [99, 102, 241]], // elevated blind spot
  [1.0, [168, 85, 247]],  // high monitoring blind spot
];

export function pm25ToRgba(pm25: number, darkMode: boolean, edgeFactor = 1.0): RGBA {
  // High-contrast Apple Weather AQI palette across Hanoi operating range 15..90 ug/m^3
  const t = Math.max(0, Math.min(1, (pm25 - 15) / 75));
  const baseAlpha = (darkMode ? 88 : 74) + Math.pow(t, 0.85) * (darkMode ? 76 : 74);
  const alpha = Math.round(baseAlpha * Math.max(0, Math.min(1, edgeFactor)));
  return interpolateStops(t, PM25_STOPS, alpha);
}

export function emissionToRgba(flux: number, maxFlux: number, darkMode: boolean): RGBA {
  const denom = Math.max(maxFlux, 0.5);
  const ratio = Math.max(0, Math.min(1, flux / denom));
  if (ratio < 0.04) {
    return [0, 0, 0, 0];
  }
  const shaped = Math.pow(ratio, 0.72);
  const alpha = Math.round((darkMode ? 70 : 55) + shaped * (darkMode ? 145 : 155));
  return interpolateStops(shaped, EMISSION_STOPS, alpha);
}

export function uncertaintyToRgba(
  stdVal: number,
  minStd: number,
  maxStd: number,
  darkMode: boolean,
  edgeFactor = 1.0,
): RGBA {
  const span = Math.max(maxStd - minStd, 1e-6);
  const t = Math.max(0, Math.min(1, (stdVal - minStd) / span));
  const alpha = Math.round(((darkMode ? 42 : 30) + t * (darkMode ? 112 : 102)) * edgeFactor);
  return interpolateStops(t, UNCERTAINTY_STOPS, alpha);
}

export function riskBadgeColor(pm25: number): { bg: string; text: string; dot: string } {
  if (pm25 <= 15) {
    return { bg: "bg-emerald-500/15", text: "text-emerald-600 dark:text-emerald-400", dot: "#34C759" };
  }
  if (pm25 <= 35) {
    return { bg: "bg-amber-500/15", text: "text-amber-600 dark:text-amber-400", dot: "#FFCC00" };
  }
  if (pm25 <= 55) {
    return { bg: "bg-orange-500/15", text: "text-orange-600 dark:text-orange-400", dot: "#FF9F0A" };
  }
  if (pm25 <= 90) {
    return { bg: "bg-red-500/15", text: "text-red-600 dark:text-red-400", dot: "#FF453A" };
  }
  return { bg: "bg-purple-500/15", text: "text-purple-600 dark:text-purple-400", dot: "#AF52DE" };
}
