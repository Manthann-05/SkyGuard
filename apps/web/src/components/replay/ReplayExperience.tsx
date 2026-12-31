"use client";

import dynamic from "next/dynamic";
import Link from "next/link";
import { useEffect, useState } from "react";
import { DataSourceBadge, StatusBadge } from "@/components/ui/StatusBadge";
import { BrandMark } from "@/components/ui/BrandMark";
import { ThemeToggle } from "@/components/ui/ThemeControl";
import type { SeriesPoint, Station, StationSeries } from "@/lib/api";
import { formatIst } from "@/lib/format";
import { useApiResource } from "@/lib/useApiResource";

const TelemetryRig3D = dynamic(
  () => import("@/components/scenes/TelemetryRig3D").then((m) => m.TelemetryRig3D),
  {
    ssr: false,
    loading: () => (
      <div className="flex h-[260px] items-center justify-center rounded-[12px] bg-surface-muted text-sm font-semibold text-muted">
        Loading 3D replay rig…
      </div>
    ),
  },
);

const SERIES_LIMIT = 168;
const PLAYBACK_INTERVAL_MS = 900;
const PLAYBACK_RATES = [0.5, 1, 2] as const;

export function ReplayExperience() {
  const stations = useApiResource<Station[]>("/stations?limit=500");
  const [selectedStationId, setSelectedStationId] = useState("");
  const stationList = stations.status === "success" ? stations.data : [];
  const stationId = selectedStationId || stationList[0]?.id || "IND-DEL-MUNG";

  return (
    <div className="min-h-screen bg-chart text-ink">
      <header className="sticky top-0 z-40 border-b-2 border-ink bg-surface">
        <div className="mx-auto flex max-w-[1440px] flex-wrap items-center justify-between gap-4 px-5 py-3.5 sm:px-8">
          <Link href="/" className="flex items-center gap-3">
            <BrandMark />
            <span className="display-wdth text-xl font-bold">SkyGuard Replay</span>
          </Link>
          <div className="flex flex-wrap gap-2">
            <Link
              href="/console"
              className="inline-flex min-h-10 items-center rounded-[6px] border-2 border-ink bg-surface-muted px-3 text-xs font-bold"
            >
              Console
            </Link>
            <Link
              href="/lab"
              className="inline-flex min-h-10 items-center rounded-[6px] border-2 border-ink bg-isobar px-3 text-xs font-bold text-white"
            >
              Fault Lab
            </Link>
            <ThemeToggle />
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-6xl px-5 py-10 sm:px-8">
        <header className="border-b-2 border-ink pb-7">
          <div className="mb-3 flex flex-wrap items-center gap-3">
            <span className="text-xs font-bold uppercase tracking-[0.2em] text-isobar">
              Observation Time Machine
            </span>
            <DataSourceBadge source={stations.source} onRetry={stations.retry} />
          </div>
          <h1 className="display-wdth text-5xl font-bold leading-[0.94] sm:text-7xl">
            Follow the evidence.
          </h1>
          <p className="mt-4 max-w-2xl text-base leading-7 text-muted">
            Scrub hour by hour through station readings, imputations, and AI verdicts while the 3D
            telemetry rig updates in real time.
          </p>
        </header>

        <section className="mt-8">
          <label className="block max-w-xl">
            <span className="text-xs font-bold uppercase tracking-[0.16em] text-muted">
              Select station
            </span>
            <select
              className="sg-card-3d-sm mt-2 min-h-12 w-full bg-surface px-4 text-sm font-bold text-ink focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-isobar"
              value={stationId}
              onChange={(event) => setSelectedStationId(event.target.value)}
            >
              {stationList.map((s) => (
                <option key={s.id} value={s.id}>
                  {s.name} · {s.id} ({s.region ?? "india"})
                </option>
              ))}
            </select>
          </label>
          <StationReplay key={stationId} stationId={stationId} />
        </section>
      </main>
    </div>
  );
}

function StationReplay({ stationId }: { stationId: string }) {
  const series = useApiResource<StationSeries>(
    `/stations/${encodeURIComponent(stationId)}/series?limit=${SERIES_LIMIT}`,
  );
  const [playing, setPlaying] = useState(false);
  const [index, setIndex] = useState(0);
  const [rate, setRate] = useState<(typeof PLAYBACK_RATES)[number]>(1);

  const points = series.status === "success" ? series.data.points : [];

  useEffect(() => {
    if (!playing || points.length < 2) return;
    const timer = window.setInterval(() => {
      setIndex((curr) => {
        if (curr >= points.length - 1) {
          setPlaying(false);
          return curr;
        }
        return curr + 1;
      });
    }, PLAYBACK_INTERVAL_MS / rate);
    return () => window.clearInterval(timer);
  }, [playing, points.length, rate]);

  useEffect(() => {
    setIndex(Math.max(0, points.length - 16));
    setPlaying(false);
  }, [stationId, points.length]);

  const currentIndex = Math.min(index, Math.max(0, points.length - 1));
  const point = points[currentIndex];
  if (!point) return null;

  return (
    <div className="mt-6 space-y-6">
      {/* Controls */}
      <div className="sg-card-3d grid gap-4 p-5 sm:grid-cols-[1fr_auto] sm:items-end">
        <div>
          <label htmlFor="replay-scrubber" className="font-mono text-xs font-bold uppercase">
            Frame {currentIndex + 1} / {points.length} · {formatIst(point.ts)} IST
          </label>
          <input
            id="replay-scrubber"
            type="range"
            min={0}
            max={Math.max(0, points.length - 1)}
            value={currentIndex}
            onChange={(e) => {
              setPlaying(false);
              setIndex(Number(e.target.value));
            }}
            className="mt-3 min-h-10 w-full accent-isobar"
          />
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={() => {
              if (currentIndex >= points.length - 1) setIndex(0);
              setPlaying((p) => !p);
            }}
            className="sg-btn-shadow min-h-11 min-w-24 rounded-[6px] border-2 border-ink bg-isobar px-4 text-sm font-bold text-white"
          >
            {playing ? "Pause" : "Play"}
          </button>
          <button
            type="button"
            onClick={() => {
              setPlaying(false);
              setIndex((c) => Math.max(0, c - 1));
            }}
            disabled={currentIndex === 0}
            className="min-h-11 rounded-[6px] border-2 border-ink bg-surface px-3 text-sm font-bold disabled:opacity-40"
          >
            Prev
          </button>
          <button
            type="button"
            onClick={() => {
              setPlaying(false);
              setIndex((c) => Math.min(points.length - 1, c + 1));
            }}
            disabled={currentIndex >= points.length - 1}
            className="min-h-11 rounded-[6px] border-2 border-ink bg-surface px-3 text-sm font-bold disabled:opacity-40"
          >
            Next
          </button>
          <select
            aria-label="Playback speed"
            value={rate}
            onChange={(e) => {
              const found = PLAYBACK_RATES.find((r) => r === Number(e.target.value));
              if (found) setRate(found);
            }}
            className="min-h-11 rounded-[6px] border-2 border-ink bg-surface-muted px-2.5 text-xs font-bold"
          >
            {PLAYBACK_RATES.map((r) => (
              <option key={r} value={r}>
                {r}×
              </option>
            ))}
          </select>
        </div>
      </div>

      {/* 3D + Telemetry Detail */}
      <div className="grid gap-6 lg:grid-cols-[0.85fr_1.15fr]">
        <div className="sg-stage-frame p-3">
          <TelemetryRig3D
            tC={point.t_c}
            pHpa={point.p_hpa}
            rhPct={point.rh_pct}
            verdict={point.verdict_class}
            heightClass="h-[280px]"
          />
        </div>
        <ReplayCard point={point} />
      </div>
    </div>
  );
}

function ReplayCard({ point }: { point: SeriesPoint }) {
  const kind =
    !point.verdict_class || point.verdict_class === "normal"
      ? "clear"
      : point.verdict_class === "weather_event"
        ? "weather"
        : "fault";
  return (
    <article className="sg-card-3d flex flex-col justify-between p-6" aria-live="polite">
      <div>
        <div className="flex flex-wrap items-center justify-between gap-2">
          <StatusBadge kind={kind} label={point.verdict_class?.replaceAll("_", " ") ?? "normal"} />
          <span className="font-mono text-xs font-bold uppercase text-muted">
            {point.source}
            {point.simulated ? " · Simulated" : ""}
          </span>
        </div>

        <dl className="mt-6 grid gap-3 sm:grid-cols-3">
          <ReadingBox label="Temperature" raw={point.t_c} imp={point.imputed_t_c} unit="°C" />
          <ReadingBox label="Pressure" raw={point.p_hpa} imp={point.imputed_p_hpa} unit="hPa" />
          <ReadingBox label="Humidity" raw={point.rh_pct} imp={point.imputed_rh_pct} unit="%" />
        </dl>
      </div>

      <div className="mt-6 border-t-2 border-rule pt-4">
        <p className="font-mono text-xs font-bold uppercase text-muted">
          Severity: {point.severity_level ?? "info"} · Confidence:{" "}
          {typeof point.confidence === "number" ? `${(point.confidence * 100).toFixed(0)}%` : "—"}
        </p>
        <p className="mt-2 text-sm leading-6 text-ink">
          {point.explanation ?? "Observation within normal expected parameters."}
        </p>
      </div>
    </article>
  );
}

function ReadingBox({
  label,
  raw,
  imp,
  unit,
}: {
  label: string;
  raw: number | null | undefined;
  imp: number | null | undefined;
  unit: string;
}) {
  return (
    <div className="rounded-[8px] border-2 border-ink bg-surface-muted p-3.5">
      <dt className="text-[10px] font-bold uppercase tracking-wider text-muted">{label}</dt>
      <dd className="display-wdth tabular-nums mt-1 text-2xl font-bold">
        {typeof raw === "number" ? `${raw.toFixed(1)}` : "—"}
        <span className="ml-1 font-mono text-xs font-bold text-muted">{unit}</span>
      </dd>
      <dd className="mt-1 font-mono text-[11px] text-occluded">
        {typeof imp === "number" ? `Imputed: ${imp.toFixed(1)} ${unit}` : "Raw intact"}
      </dd>
    </div>
  );
}
