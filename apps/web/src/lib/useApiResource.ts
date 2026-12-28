"use client";

import { useEffect, useState } from "react";
import { fetchApi, getErrorMessage } from "@/lib/api";

type ResourceState<T> =
  { status: "loading" } | { status: "error"; message: string } | { status: "success"; data: T };

export function useApiResource<T>(path: string) {
  const [state, setState] = useState<ResourceState<T>>({ status: "loading" });
  const [reloadId, setReloadId] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    setState({ status: "loading" });

    fetchApi<T>(path, controller.signal)
      .then((data) => setState({ status: "success", data }))
      .catch((error: unknown) => {
        if (!controller.signal.aborted) {
          setState({ status: "error", message: getErrorMessage(error) });
        }
      });

    return () => controller.abort();
  }, [path, reloadId]);

  return { ...state, retry: () => setReloadId((current) => current + 1) };
}
