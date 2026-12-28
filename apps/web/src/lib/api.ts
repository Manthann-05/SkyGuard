import type { components } from "@skyguard/contracts";

export type Station = components["schemas"]["StationResponse"];
export type StationSeries = components["schemas"]["StationSeriesResponse"];
export type SeriesPoint = components["schemas"]["SeriesPoint"];
export type Alert = components["schemas"]["AlertItem"];
export type SensorHealth = components["schemas"]["SensorHealthItem"];
export type ModelInfo = components["schemas"]["ModelInfoResponse"];
export type HealthStatus = components["schemas"]["HealthzResponse"];

const API_BASE = process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000/api/v1";

export async function fetchApi<T>(path: string, signal?: AbortSignal): Promise<T> {
  const response = await fetch(`${API_BASE}${path}`, {
    cache: "no-store",
    signal,
  });

  if (!response.ok) {
    let message = `Request failed (${response.status})`;
    try {
      const body: unknown = await response.json();
      if (
        typeof body === "object" &&
        body !== null &&
        "detail" in body &&
        typeof body.detail === "string"
      ) {
        message = body.detail;
      }
    } catch {
      // Keep the HTTP status when the server does not return a JSON error body.
    }
    throw new Error(message);
  }

  return (await response.json()) as T;
}

export function getErrorMessage(error: unknown): string {
  return error instanceof Error ? error.message : "The request could not be completed.";
}
