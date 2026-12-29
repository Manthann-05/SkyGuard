"use client";

import dynamic from "next/dynamic";
import type { Station } from "@/lib/api";
import { StationGlobeFallback } from "./StationGlobeFallback";

const GlobeCanvas = dynamic(() => import("./GlobeCanvas").then((module) => module.GlobeCanvas), {
  ssr: false,
  loading: () => (
    <StationGlobeFallback stations={[]} label="Loading the station coordinate view…" />
  ),
});

export function StationGlobe({ stations, label }: { stations: Station[]; label: string }) {
  return (
    <div className="relative">
      <GlobeCanvas stations={stations} />
      <p className="mt-2 text-center text-xs text-ink/70">{label}</p>
    </div>
  );
}
