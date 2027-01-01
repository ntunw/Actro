import type {
  HealthResponse,
  HourlyStateResponse,
  InversionResponse,
  SensorOptimizeResponse,
  SiteAuditResponse,
  ValidationBenchmarkResponse,
} from "../types/api";

const API_BASE = "";

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

async function fetchJson<T>(url: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API_BASE}${url}`, init);
  if (!response.ok) {
    let detail = `Lỗi máy chủ (HTTP ${response.status})`;
    try {
      const body = (await response.json()) as { detail?: string };
      if (typeof body.detail === "string" && body.detail.trim().length > 0) {
        detail = body.detail;
      }
    } catch {
      // Keep fallback message
    }
    throw new ApiError(response.status, detail);
  }
  return (await response.json()) as T;
}

export function fetchHealth(signal?: AbortSignal): Promise<HealthResponse> {
  return fetchJson<HealthResponse>("/api/health", { signal });
}

export function fetchHourlyState(
  hourIndex: number,
  signal?: AbortSignal,
): Promise<HourlyStateResponse> {
  return fetchJson<HourlyStateResponse>(`/api/state?hour_index=${encodeURIComponent(hourIndex)}`, {
    signal,
  });
}

export function fetchInversion(signal?: AbortSignal): Promise<InversionResponse> {
  return fetchJson<InversionResponse>("/api/inversion", { signal });
}

export function fetchOptimizeSensors(
  k: number,
  excludeWater = true,
  signal?: AbortSignal,
): Promise<SensorOptimizeResponse> {
  return fetchJson<SensorOptimizeResponse>("/api/sensors/optimize", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ k, exclude_water: excludeWater }),
    signal,
  });
}

export function fetchSiteAudit(
  lat: number,
  lon: number,
  hourIndex: number,
  signal?: AbortSignal,
): Promise<SiteAuditResponse> {
  const params = new URLSearchParams({
    lat: lat.toFixed(6),
    lon: lon.toFixed(6),
    hour_index: String(hourIndex),
  });
  return fetchJson<SiteAuditResponse>(`/api/audit/site?${params.toString()}`, { signal });
}

export function fetchValidationBenchmark(
  signal?: AbortSignal,
): Promise<ValidationBenchmarkResponse> {
  return fetchJson<ValidationBenchmarkResponse>("/api/validation/benchmark", { signal });
}
