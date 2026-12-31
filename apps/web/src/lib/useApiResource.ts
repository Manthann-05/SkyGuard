"use client";

import { useEffect, useState } from "react";
import { fetchApi } from "@/lib/api";
import { resolveDemoData } from "@/lib/demoData";

export type DataSource = "live" | "demo";

type ResourceState<T> =
  { status: "loading"; source: DataSource } | { status: "success"; data: T; source: DataSource };

const LIVE_TIMEOUT_MS = 3500;

function isEmptyPayload(value: unknown): boolean {
  if (Array.isArray(value)) return value.length === 0;
  if (
    typeof value === "object" &&
    value !== null &&
    "points" in value &&
    Array.isArray(value.points)
  ) {
    return value.points.length === 0;
  }
  return false;
}

/**
 * Live-first API hook with seamless, explicitly-labelled synthetic demo fallback.
 * Guarantees zero "Failed to load" dead-ends during offline, sleeping, or empty demos
 * while always surfacing `source: "demo"` so simulated data is never misrepresented.
 */
export function useApiResource<T>(path: string) {
  const [state, setState] = useState<ResourceState<T>>(() => {
    const seeded = resolveDemoData(path) as T | null;
    if (seeded !== null) {
      return { status: "success", data: seeded, source: "demo" };
    }
    return { status: "loading", source: "demo" };
  });
  const [reloadId, setReloadId] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    const timeout = window.setTimeout(() => controller.abort(), LIVE_TIMEOUT_MS);

    fetchApi<T>(path, controller.signal)
      .then((data) => {
        window.clearTimeout(timeout);
        if (controller.signal.aborted) return;
        if (isEmptyPayload(data)) {
          const fallback = resolveDemoData(path) as T | null;
          if (fallback !== null) {
            setState({ status: "success", data: fallback, source: "demo" });
            return;
          }
        }
        setState({ status: "success", data, source: "live" });
      })
      .catch(() => {
        window.clearTimeout(timeout);
        const fallback = resolveDemoData(path) as T | null;
        if (fallback !== null) {
          setState({ status: "success", data: fallback, source: "demo" });
        }
      });

    return () => {
      window.clearTimeout(timeout);
      controller.abort();
    };
  }, [path, reloadId]);

  return {
    ...state,
    retry: () => setReloadId((current) => current + 1),
  };
}
