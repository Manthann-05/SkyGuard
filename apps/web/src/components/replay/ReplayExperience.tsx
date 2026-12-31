"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { ErrorState, LoadingState } from "@/components/ResourceState";
import type { SeriesPoint, Station, StationSeries } from "@/lib/api";
import { formatIst } from "@/lib/format";
import { useApiResource } from "@/lib/useApiResource";

const SERIES_LIMIT = 168;
const PLAYBACK_INTERVAL_MS = 1000;
const PLAYBACK_RATES = [0.5, 1, 2] as const;

export function ReplayExperience() {
  const stations = useApiResource<Station[]>("/stations?limit=500");
  const [selectedStationId, setSelectedStationId] = useState("");
  const stationId =
    selectedStationId || (stations.status === "success" ? (stations.data[0]?.id ?? "") : "");

  return (
    <main className="mx-auto max-w-5xl px-5 py-8 sm:px-8 sm:py-10">
      <Link
        href="/"
        className="inline-flex min-h-11 items-center font-semibold text-isobar underline underline-offset-4 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-isobar"
      >
        ← Field notes
      </Link>
      <header className="mt-5 border-b-2 border-ink pb-6">
        <p className="text-xs font-bold uppercase tracking-[0.16em] text-isobar">
          Observation replay
        </p>
        <h1 className="display-wdth mt-2 text-4xl font-bold tracking-tight sm:text-6xl">
          Follow the evidence.
        </h1>
        <p className="mt-4 max-w-2xl text-sm leading-6 text-ink/80">
          Step through the station series returned by the API. Replay starts only when you press
          Play. Measured values, imputations, verdicts, and simulated status are shown as reported.
        </p>
      </header>

      <section className="mt-8" aria-labelledby="replay-station-heading">
        <h2 id="replay-station-heading" className="text-xs font-bold uppercase tracking-[0.15em]">
          Select station
        </h2>
        {stations.status === "loading" ? (
          <div className="mt-3">
            <LoadingState label="stations" />
          </div>
        ) : stations.status === "error" ? (
          <div className="mt-3">
            <ErrorState message={stations.message} onRetry={stations.retry} />
          </div>
        ) : stations.data.length === 0 ? (
          <p className="mt-3 border border-ink/40 bg-chart p-5 text-sm text-ink/75">
            The API returned no stations to replay.
          </p>
        ) : (
          <>
            <label className="mt-3 block max-w-xl">
              <span className="sr-only">Station</span>
              <select
                className="min-h-11 w-full border-2 border-ink bg-chart px-3 text-sm text-ink focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-isobar"
                value={stationId}
                onChange={(event) => setSelectedStationId(event.target.value)}
              >
                {stations.data.map((station) => (
                  <option key={station.id} value={station.id}>
                    {station.name} · {station.id}
                    {station.region ? ` · ${station.region}` : ""}
                    {station.simulated ? " · Simulated" : ""}
                  </option>
                ))}
              </select>
            </label>
            {stationId ? <StationReplay key={stationId} stationId={stationId} /> : null}
          </>
        )}
      </section>
    </main>
  );
}

function StationReplay({ stationId }: { stationId: string }) {
  const encodedId = encodeURIComponent(stationId);
  const series = useApiResource<StationSeries>(
    `/stations/${encodedId}/series?limit=${SERIES_LIMIT}`,
  );
  const [playing, setPlaying] = useState(false);
  const [index, setIndex] = useState(0);
  const [rate, setRate] = useState<(typeof PLAYBACK_RATES)[number]>(1);

  const points = series.status === "success" ? series.data.points : [];

  useEffect(() => {
    if (!playing || points.length < 2) {
      return;
    }

    const timer = window.setInterval(() => {
      setIndex((current) => {
        if (current >= points.length - 1) {
          setPlaying(false);
          return current;
        }
        return current + 1;
      });
    }, PLAYBACK_INTERVAL_MS / rate);

    return () => window.clearInterval(timer);
  }, [playing, points.length, rate]);

  useEffect(() => {
    if (series.status === "success") {
      setIndex(0);
      setPlaying(false);
    }
  }, [series.status, stationId]);

  if (series.status === "loading") {
    return (
      <div className="mt-6">
        <LoadingState label="station observations" />
      </div>
    );
  }
  if (series.status === "error") {
    return (
      <div className="mt-6">
        <ErrorState message={series.message} onRetry={series.retry} />
      </div>
    );
  }
  if (points.length === 0) {
    return (
      <p className="mt-6 border border-ink/40 bg-chart p-5 text-sm text-ink/75">
        No observations are available for this station yet.
      </p>
    );
  }

  const currentIndex = Math.min(index, points.length - 1);
  const point = points[currentIndex];
  if (!point) {
    return null;
  }

  return (
    <div className="mt-6">
      <div className="grid gap-4 border-y-2 border-ink py-5 sm:grid-cols-[1fr_auto] sm:items-end">
        <div>
          <label htmlFor="replay-position" className="block text-sm font-semibold">
            Observation {currentIndex + 1} of {points.length}
          </label>
          <input
            id="replay-position"
            className="mt-3 min-h-11 w-full accent-isobar"
            type="range"
            min={0}
            max={points.length - 1}
            value={currentIndex}
            onChange={(event) => {
              setPlaying(false);
              setIndex(Number(event.target.value));
            }}
          />
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <button
            className="min-h-11 min-w-20 rounded-[6px] border-2 border-ink bg-isobar px-4 text-sm font-semibold text-white focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-isobar"
            type="button"
            onClick={() => {
              if (currentIndex === points.length - 1) {
                setIndex(0);
              }
              setPlaying((current) => !current);
            }}
            aria-pressed={playing}
          >
            {playing ? "Pause" : currentIndex === points.length - 1 ? "Replay" : "Play"}
          </button>
          <button
            className="min-h-11 rounded-[6px] border-2 border-ink bg-chart px-3 text-sm font-semibold focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-isobar"
            type="button"
            onClick={() => {
              setPlaying(false);
              setIndex((current) => Math.max(0, current - 1));
            }}
            disabled={currentIndex === 0}
            aria-label="Previous observation"
          >
            Previous
          </button>
          <button
            className="min-h-11 rounded-[6px] border-2 border-ink bg-chart px-3 text-sm font-semibold focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-isobar"
            type="button"
            onClick={() => {
              setPlaying(false);
              setIndex((current) => Math.min(points.length - 1, current + 1));
            }}
            disabled={currentIndex === points.length - 1}
            aria-label="Next observation"
          >
            Next
          </button>
          <label className="flex min-h-11 items-center gap-2 text-xs font-semibold">
            Speed
            <select
              className="min-h-11 border-2 border-ink bg-chart px-2 text-ink focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-isobar"
              value={rate}
              onChange={(event) => {
                const selectedRate = PLAYBACK_RATES.find(
                  (playbackRate) => playbackRate === Number(event.target.value),
                );
                if (selectedRate) setRate(selectedRate);
              }}
            >
              {PLAYBACK_RATES.map((playbackRate) => (
                <option key={playbackRate} value={playbackRate}>
                  {playbackRate}×
                </option>
              ))}
            </select>
          </label>
        </div>
      </div>
      <ReplayObservation point={point} />
    </div>
  );
}

function ReplayObservation({ point }: { point: SeriesPoint }) {
  return (
    <article
      className="mt-6 border-2 border-ink bg-chart p-5 sm:p-8"
      aria-live="polite"
      aria-atomic="true"
    >
      <div className="flex flex-wrap items-start justify-between gap-4 border-b border-ink/30 pb-5">
        <div>
          <p className="text-xs font-bold uppercase tracking-[0.14em] text-isobar">
            Observation · {point.source}
          </p>
          <time className="mt-2 block text-lg font-semibold tabular-nums" dateTime={point.ts}>
            {formatIst(point.ts)} IST
          </time>
        </div>
        {point.simulated ? (
          <span className="border border-occluded px-2 py-1 text-xs font-bold uppercase text-occluded">
            Simulated
          </span>
        ) : null}
      </div>

      <dl className="mt-5 grid gap-4 sm:grid-cols-3">
        <Reading label="Temperature" raw={point.t_c} imputed={point.imputed_t_c} unit="°C" />
        <Reading
          label={point.pressure_type === "station" ? "Station pressure" : "Sea-level pressure"}
          raw={point.p_hpa}
          imputed={point.imputed_p_hpa}
          unit="hPa"
        />
        <Reading
          label="Relative humidity"
          raw={point.rh_pct}
          imputed={point.imputed_rh_pct}
          unit="%"
        />
      </dl>

      <div className="mt-6 border-t border-ink/30 pt-5">
        <p className="text-xs font-bold uppercase tracking-[0.14em] text-ink/65">
          Reported verdict
        </p>
        <p className="mt-2 text-lg font-bold">
          {point.verdict_class?.replaceAll("_", " ") ?? "No verdict reported"}
          {point.severity_level ? ` · ${point.severity_level}` : ""}
        </p>
        {typeof point.confidence === "number" ? (
          <p className="mt-1 text-sm tabular-nums">
            Reported confidence: {point.confidence.toFixed(2)}
          </p>
        ) : null}
        {point.explanation ? (
          <p className="mt-2 max-w-3xl text-sm leading-6 text-ink/80">{point.explanation}</p>
        ) : null}
      </div>
    </article>
  );
}

function Reading({
  label,
  raw,
  imputed,
  unit,
}: {
  label: string;
  raw: number | null | undefined;
  imputed: number | null | undefined;
  unit: string;
}) {
  return (
    <div className="border-l-2 border-isobar pl-3">
      <dt className="text-xs text-ink/65">{label}</dt>
      <dd className="mt-2 text-sm font-semibold tabular-nums">
        Measured: {typeof raw === "number" ? `${raw.toFixed(1)} ${unit}` : "Missing"}
      </dd>
      <dd className="mt-1 text-sm tabular-nums text-ink/75">
        Imputed: {typeof imputed === "number" ? `${imputed.toFixed(1)} ${unit}` : "Not reported"}
      </dd>
    </div>
  );
}
