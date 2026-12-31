"use client";

import Link from "next/link";
import { ErrorState, LoadingState } from "@/components/ResourceState";
import { SimulatedBadge } from "@/components/SimulatedBadge";
import { useApiResource } from "@/lib/useApiResource";
import type { Alert, Station, StationSeries } from "@/lib/api";
import { formatIst } from "@/lib/format";
import { formatParameter, parameterUnit } from "@/lib/format";

const SERIES_LIMIT = 168;

export function StationDetail({ stationId }: { stationId: string }) {
  const encodedId = encodeURIComponent(stationId);
  const station = useApiResource<Station>(`/stations/${encodedId}`);
  const series = useApiResource<StationSeries>(
    `/stations/${encodedId}/series?limit=${SERIES_LIMIT}`,
  );
  const alerts = useApiResource<Alert[]>(`/alerts?station_id=${encodedId}&limit=100`);

  return (
    <div className="space-y-8">
      <div>
        <Link
          href="/console"
          className="inline-flex min-h-11 items-center text-sm font-semibold text-isobar underline underline-offset-4 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-isobar"
        >
          ← Network console
        </Link>
        {station.status === "loading" ? (
          <div className="mt-4">
            <LoadingState label="station details" />
          </div>
        ) : station.status === "error" ? (
          <div className="mt-4">
            <ErrorState message={station.message} onRetry={station.retry} />
          </div>
        ) : (
          <header className="mt-4 border-b-2 border-ink pb-6">
            <p className="text-xs font-bold uppercase tracking-[0.16em] text-isobar">
              Station detail
            </p>
            <h1 className="display-wdth mt-2 text-4xl font-bold tracking-tight sm:text-6xl">
              {station.data.name}
            </h1>
            {station.data.simulated ? (
              <div className="mt-3">
                <SimulatedBadge />
              </div>
            ) : null}
            <p className="mt-2 text-sm text-ink/70">
              {station.data.id}
              {station.data.region ? ` · ${station.data.region}` : ""}
              {" · "}
              {station.data.pressure_type === "station" ? "Station pressure" : "Sea-level pressure"}
            </p>
            <dl className="mt-5 grid grid-cols-2 gap-4 text-sm sm:grid-cols-4">
              <Metadata label="Latitude" value={`${station.data.lat.toFixed(3)}°`} />
              <Metadata label="Longitude" value={`${station.data.lon.toFixed(3)}°`} />
              <Metadata label="Elevation" value={`${station.data.elevation_m} m`} />
              <Metadata label="Cadence" value={`${station.data.cadence_s} s`} />
            </dl>
          </header>
        )}
      </div>

      <section aria-labelledby="history-heading">
        <div className="mb-3 flex flex-wrap items-end justify-between gap-2">
          <div>
            <p className="text-xs font-bold uppercase tracking-[0.15em] text-isobar">
              Observations
            </p>
            <h2 id="history-heading" className="mt-1 text-2xl font-bold">
              Recent history
            </h2>
          </div>
          <p className="text-xs text-ink/70">Up to {SERIES_LIMIT} readings · times in IST</p>
        </div>
        {series.status === "loading" ? (
          <LoadingState label="station history" />
        ) : series.status === "error" ? (
          <ErrorState message={series.message} onRetry={series.retry} />
        ) : series.data.points.length === 0 ? (
          <p className="border border-ink/40 bg-chart p-5 text-sm text-ink/75">
            No observations are available for this station yet.
          </p>
        ) : (
          <>
            <div className="grid gap-3 lg:grid-cols-3">
              <ParameterChart parameter="t_c" points={series.data.points} />
              <ParameterChart parameter="p_hpa" points={series.data.points} />
              <ParameterChart parameter="rh_pct" points={series.data.points} />
            </div>
            <p className="mt-3 text-xs text-ink/70">
              Chart summarizes {series.data.count} returned observations. Filled gaps, if any, are
              shown as separate imputation values and never replace raw measurements.
            </p>
            <ObservationTable points={series.data.points.slice(-12).reverse()} />
          </>
        )}
      </section>

      <section aria-labelledby="station-alerts-heading">
        <div className="mb-3">
          <p className="text-xs font-bold uppercase tracking-[0.15em] text-warm-front">
            Review history
          </p>
          <h2 id="station-alerts-heading" className="mt-1 text-2xl font-bold">
            Alerts and verdicts
          </h2>
        </div>
        {alerts.status === "loading" ? (
          <LoadingState label="station alerts" />
        ) : alerts.status === "error" ? (
          <ErrorState message={alerts.message} onRetry={alerts.retry} />
        ) : alerts.data.length === 0 ? (
          <p className="border border-ink/40 bg-chart p-5 text-sm text-ink/75">
            No alerts were returned for this station.
          </p>
        ) : (
          <ul className="divide-y border-y border-ink/40">
            {alerts.data.map((alert) => (
              <li
                key={alert.id}
                className="grid gap-2 py-4 sm:grid-cols-[170px_1fr_auto] sm:items-start"
              >
                <time className="tabular-nums text-xs text-ink/70" dateTime={alert.opened_at}>
                  {formatIst(alert.opened_at)} IST
                </time>
                <div>
                  <p className="text-sm font-bold">
                    {alert.verdict.class.replaceAll("_", " ")} ·{" "}
                    {alert.verdict.parameters.join(", ") || "Station"}
                  </p>
                  <p className="mt-1 text-sm leading-6 text-ink/80">{alert.verdict.explanation}</p>
                  {alert.verdict.simulated ? (
                    <span className="mt-2 inline-flex border border-occluded px-1.5 py-0.5 text-[10px] font-bold uppercase text-occluded">
                      Simulated
                    </span>
                  ) : null}
                </div>
                <span className="text-xs font-semibold uppercase">
                  {alert.status} · {alert.verdict.severity_level}
                </span>
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}

function Metadata({ label, value }: { label: string; value: string }) {
  return (
    <div className="border-l-2 border-isobar pl-3">
      <dt className="text-xs text-ink/65">{label}</dt>
      <dd className="tabular-nums mt-1 font-semibold">{value}</dd>
    </div>
  );
}

function ParameterChart({
  parameter,
  points,
}: {
  parameter: "t_c" | "p_hpa" | "rh_pct";
  points: StationSeries["points"];
}) {
  const samples = points.flatMap((point, index) => {
    const raw = point[parameter];
    const imputed =
      parameter === "t_c"
        ? point.imputed_t_c
        : parameter === "p_hpa"
          ? point.imputed_p_hpa
          : point.imputed_rh_pct;
    return typeof raw === "number"
      ? [{ index, value: raw, imputed: false }]
      : typeof imputed === "number"
        ? [{ index, value: imputed, imputed: true }]
        : [];
  });
  const min = Math.min(...samples.map((sample) => sample.value));
  const max = Math.max(...samples.map((sample) => sample.value));
  const range = max - min || 1;
  const coords = samples.map((sample) => ({
    ...sample,
    x: samples.length > 1 ? 8 + (sample.index / Math.max(points.length - 1, 1)) * 284 : 150,
    y: 82 - ((sample.value - min) / range) * 64,
  }));
  const rawCoords = coords.filter((coordinate) => !coordinate.imputed);
  const path = rawCoords
    .map((coordinate, index) => {
      const prev = rawCoords[index - 1];
      const cmd = !prev || coordinate.index !== prev.index + 1 ? "M" : "L";
      return `${cmd} ${coordinate.x} ${coordinate.y}`;
    })
    .join(" ");

  return (
    <figure className="border-2 border-ink bg-chart p-3">
      <figcaption className="flex items-baseline justify-between gap-2">
        <span className="text-sm font-bold">{formatParameter(parameter)}</span>
        <span className="text-xs text-ink/70">{parameterUnit(parameter)}</span>
      </figcaption>
      {samples.length === 0 ? (
        <p className="mt-4 min-h-24 content-center text-sm text-ink/70">
          No measurements or imputations available.
        </p>
      ) : (
        <>
          <svg
            viewBox="0 0 300 92"
            role="img"
            aria-label={`${formatParameter(parameter)} trend. ${samples.length} points; range ${min.toFixed(1)} to ${max.toFixed(1)} ${parameterUnit(parameter)}.`}
            className="mt-3 h-28 w-full"
          >
            <line x1="8" y1="84" x2="292" y2="84" stroke="currentColor" strokeOpacity="0.35" />
            {path ? <path d={path} fill="none" stroke="#1F5AA6" strokeWidth="2.5" /> : null}
            {coords
              .filter((coordinate) => coordinate.imputed)
              .map((coordinate) => (
                <circle
                  key={`${coordinate.index}-${parameter}`}
                  cx={coordinate.x}
                  cy={coordinate.y}
                  r="3.5"
                  fill="#E9EEF0"
                  stroke="#6B3FA0"
                  strokeWidth="2"
                />
              ))}
            {coords
              .filter((coordinate) => !coordinate.imputed)
              .map((coordinate) => (
                <circle
                  key={`${coordinate.index}-${parameter}`}
                  cx={coordinate.x}
                  cy={coordinate.y}
                  r="1.5"
                  fill="#1F5AA6"
                />
              ))}
          </svg>
          <p className="tabular-nums text-xs text-ink/75">
            Min {min.toFixed(1)} · Max {max.toFixed(1)} · {samples.length} measured/imputed points
          </p>
        </>
      )}
    </figure>
  );
}

function ObservationTable({ points }: { points: StationSeries["points"] }) {
  return (
    <div className="mt-6 overflow-x-auto border-2 border-ink">
      <table className="w-full min-w-[700px] border-collapse text-left text-xs">
        <caption className="bg-chart px-3 py-2 text-left font-semibold">
          Latest 12 observations. Imputations are displayed separately from raw values.
        </caption>
        <thead className="bg-ink text-chart">
          <tr>
            <th scope="col" className="p-3">
              Timestamp (IST)
            </th>
            <th scope="col" className="p-3">
              T °C
            </th>
            <th scope="col" className="p-3">
              P hPa
            </th>
            <th scope="col" className="p-3">
              RH %
            </th>
            <th scope="col" className="p-3">
              Verdict
            </th>
            <th scope="col" className="p-3">
              Source
            </th>
          </tr>
        </thead>
        <tbody className="divide-y divide-ink/20 bg-chart">
          {points.map((point) => (
            <tr key={point.ts}>
              <th scope="row" className="whitespace-nowrap p-3 font-medium">
                {formatIst(point.ts)}
              </th>
              <td className="tabular-nums p-3">{renderValue(point.t_c, point.imputed_t_c)}</td>
              <td className="tabular-nums p-3">{renderValue(point.p_hpa, point.imputed_p_hpa)}</td>
              <td className="tabular-nums p-3">
                {renderValue(point.rh_pct, point.imputed_rh_pct)}
              </td>
              <td className="p-3">
                {point.verdict_class ? point.verdict_class.replaceAll("_", " ") : "—"}
                {point.simulated ? " · Simulated" : ""}
              </td>
              <td className="p-3">{point.source}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function renderValue(raw: number | null | undefined, imputed: number | null | undefined): string {
  if (typeof raw === "number") {
    return `${raw.toFixed(1)}${typeof imputed === "number" ? ` (imputed ${imputed.toFixed(1)})` : ""}`;
  }
  return typeof imputed === "number" ? `Missing (imputed ${imputed.toFixed(1)})` : "Missing";
}
