"use client";

import dynamic from "next/dynamic";
import Link from "next/link";
import { DataSourceBadge, StatusBadge } from "@/components/ui/StatusBadge";
import type { Alert, Station, StationSeries } from "@/lib/api";
import { formatIst, formatParameter, parameterUnit } from "@/lib/format";
import { useApiResource } from "@/lib/useApiResource";

const TelemetryRig3D = dynamic(
  () => import("@/components/scenes/TelemetryRig3D").then((m) => m.TelemetryRig3D),
  {
    ssr: false,
    loading: () => (
      <div className="flex h-[280px] items-center justify-center rounded-[12px] bg-surface-muted text-sm font-semibold text-muted">
        Loading 3D sensor rig…
      </div>
    ),
  },
);

const SERIES_LIMIT = 168;

export function StationDetail({ stationId }: { stationId: string }) {
  const encodedId = encodeURIComponent(stationId);
  const station = useApiResource<Station>(`/stations/${encodedId}`);
  const series = useApiResource<StationSeries>(
    `/stations/${encodedId}/series?limit=${SERIES_LIMIT}`,
  );
  const alerts = useApiResource<Alert[]>(`/alerts?station_id=${encodedId}&limit=100`);

  const stationData = station.status === "success" ? station.data : null;
  const seriesData = series.status === "success" ? series.data : null;
  const alertList = alerts.status === "success" ? alerts.data : [];
  const latest = seriesData?.points.at(-1);

  return (
    <div className="space-y-10">
      <div>
        <Link
          href="/console"
          className="inline-flex min-h-11 items-center rounded-[6px] border-2 border-ink bg-surface px-4 text-sm font-bold hover:bg-surface-muted"
        >
          ← Network console
        </Link>

        <header className="mt-5 grid gap-6 border-b-2 border-ink pb-8 lg:grid-cols-[1.25fr_0.75fr] lg:items-center">
          <div>
            <div className="mb-3 flex flex-wrap items-center gap-3">
              <span className="text-xs font-bold uppercase tracking-[0.18em] text-isobar">
                Station Telemetry Detail
              </span>
              <DataSourceBadge
                source={series.source}
                onRetry={() => {
                  station.retry();
                  series.retry();
                  alerts.retry();
                }}
              />
            </div>
            <h1 className="display-wdth text-5xl font-bold leading-[0.94] sm:text-6xl">
              {stationData?.name ?? stationId}
            </h1>
            <p className="mt-3 font-mono text-sm font-semibold text-muted">
              {stationId}
              {stationData?.region ? ` · ${stationData.region.toUpperCase()}` : ""}
              {" · "}
              {stationData?.pressure_type === "sea_level"
                ? "Sea-level pressure"
                : "Station pressure"}
            </p>
            <dl className="mt-6 grid grid-cols-2 gap-3 sm:grid-cols-4">
              <MetaCard
                label="Latitude"
                value={stationData ? `${stationData.lat.toFixed(3)}°` : "—"}
              />
              <MetaCard
                label="Longitude"
                value={stationData ? `${stationData.lon.toFixed(3)}°` : "—"}
              />
              <MetaCard
                label="Elevation"
                value={stationData ? `${stationData.elevation_m} m` : "—"}
              />
              <MetaCard label="Cadence" value={stationData ? `${stationData.cadence_s} s` : "—"} />
            </dl>
          </div>

          <div className="sg-stage-frame p-3">
            <TelemetryRig3D
              tC={latest?.t_c}
              pHpa={latest?.p_hpa}
              rhPct={latest?.rh_pct}
              verdict={latest?.verdict_class}
              heightClass="h-[250px] sm:h-[280px]"
            />
            <div className="mt-2 flex items-center justify-between px-1 text-xs font-bold text-muted">
              <span>Live 3D T / P / RH Rig</span>
              <StatusBadge
                kind={
                  !latest?.verdict_class || latest.verdict_class === "normal"
                    ? "clear"
                    : latest.verdict_class === "weather_event"
                      ? "weather"
                      : "fault"
                }
                label={latest?.verdict_class?.replaceAll("_", " ") ?? "normal"}
              />
            </div>
          </div>
        </header>
      </div>

      {/* Barograph Charts */}
      <section aria-labelledby="history-heading">
        <div className="mb-4 flex flex-wrap items-end justify-between gap-2">
          <div>
            <p className="text-xs font-bold uppercase tracking-[0.18em] text-isobar">
              Barograph Traces
            </p>
            <h2 id="history-heading" className="display-wdth mt-1 text-3xl font-bold">
              Recent Observations
            </h2>
          </div>
          <p className="font-mono text-xs text-muted">
            {seriesData?.count ?? 0} readings · Hollow purple markers = separate imputations
          </p>
        </div>

        {seriesData && seriesData.points.length > 0 ? (
          <>
            <div className="grid gap-4 lg:grid-cols-3">
              <ParameterChart parameter="t_c" points={seriesData.points} color="#C93326" />
              <ParameterChart parameter="p_hpa" points={seriesData.points} color="#1D4ED8" />
              <ParameterChart parameter="rh_pct" points={seriesData.points} color="#157347" />
            </div>
            <ObservationTable points={seriesData.points.slice(-14).reverse()} />
          </>
        ) : null}
      </section>

      {/* Station Alert History */}
      <section aria-labelledby="station-alerts-heading">
        <div className="mb-4">
          <p className="text-xs font-bold uppercase tracking-[0.18em] text-warm-front">
            Audit History
          </p>
          <h2 id="station-alerts-heading" className="display-wdth mt-1 text-3xl font-bold">
            Alerts &amp; Verdicts
          </h2>
        </div>

        {alertList.length === 0 ? (
          <div className="sg-card-3d-sm p-6 text-sm font-medium text-muted">
            No active fault alerts for this station in the current window — all readings are within
            expected bounds.
          </div>
        ) : (
          <div className="space-y-4">
            {alertList.map((alert) => (
              <article key={alert.id} className="sg-card-3d p-5">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex flex-wrap items-center gap-2">
                    <StatusBadge
                      kind={
                        alert.verdict.class === "weather_event"
                          ? "weather"
                          : alert.verdict.class === "normal"
                            ? "clear"
                            : "fault"
                      }
                      label={alert.verdict.class.replaceAll("_", " ")}
                    />
                    <span className="font-mono text-xs font-bold uppercase text-muted">
                      {alert.verdict.severity_level} · {(alert.verdict.confidence * 100).toFixed(0)}
                      % conf
                    </span>
                  </div>
                  <time className="font-mono text-xs text-muted" dateTime={alert.opened_at}>
                    {formatIst(alert.opened_at)} IST
                  </time>
                </div>
                <p className="mt-3 text-sm leading-6 text-ink">{alert.verdict.explanation}</p>
                {alert.verdict.evidence.length > 0 ? (
                  <div className="mt-3 flex flex-wrap gap-2">
                    {alert.verdict.evidence.map((ev, idx) => (
                      <span
                        key={idx}
                        className="rounded border border-ink bg-surface-muted px-2 py-0.5 font-mono text-[11px] font-semibold"
                      >
                        {String(ev.layer ?? "")}: {String(ev.code ?? "")}{" "}
                        {ev.value !== undefined ? `(${String(ev.value)})` : ""}
                      </span>
                    ))}
                  </div>
                ) : null}
              </article>
            ))}
          </div>
        )}
      </section>
    </div>
  );
}

function MetaCard({ label, value }: { label: string; value: string }) {
  return (
    <div className="sg-card-3d-sm p-3.5">
      <dt className="text-[10px] font-bold uppercase tracking-[0.16em] text-muted">{label}</dt>
      <dd className="tabular-nums mt-1 font-mono text-base font-bold">{value}</dd>
    </div>
  );
}

function ParameterChart({
  parameter,
  points,
  color,
}: {
  parameter: "t_c" | "p_hpa" | "rh_pct";
  points: StationSeries["points"];
  color: string;
}) {
  const samples = points.flatMap((point, index) => {
    const raw = point[parameter];
    const imputed =
      parameter === "t_c"
        ? point.imputed_t_c
        : parameter === "p_hpa"
          ? point.imputed_p_hpa
          : point.imputed_rh_pct;
    const items: Array<{ index: number; value: number; imputed: boolean }> = [];
    if (typeof raw === "number") items.push({ index, value: raw, imputed: false });
    if (typeof imputed === "number") items.push({ index, value: imputed, imputed: true });
    return items;
  });

  const min = samples.length ? Math.min(...samples.map((s) => s.value)) : 0;
  const max = samples.length ? Math.max(...samples.map((s) => s.value)) : 1;
  const range = max - min || 1;
  const coords = samples.map((sample) => ({
    ...sample,
    x: 10 + (sample.index / Math.max(points.length - 1, 1)) * 280,
    y: 86 - ((sample.value - min) / range) * 68,
  }));

  const rawCoords = coords.filter((c) => !c.imputed);
  const path = rawCoords
    .map((c, idx) => {
      const prev = rawCoords[idx - 1];
      const cmd = !prev || c.index !== prev.index + 1 ? "M" : "L";
      return `${cmd} ${c.x} ${c.y}`;
    })
    .join(" ");

  return (
    <figure className="sg-card-3d p-4">
      <figcaption className="flex items-baseline justify-between gap-2">
        <span className="display-wdth text-lg font-bold">{formatParameter(parameter)}</span>
        <span className="font-mono text-xs font-bold text-muted">{parameterUnit(parameter)}</span>
      </figcaption>
      <svg
        viewBox="0 0 300 98"
        role="img"
        aria-label={`${formatParameter(parameter)} trace ranging ${min.toFixed(1)} to ${max.toFixed(1)} ${parameterUnit(parameter)}`}
        className="mt-3 h-32 w-full"
      >
        <line x1="10" y1="88" x2="290" y2="88" stroke="var(--color-rule)" strokeWidth="1.5" />
        <line
          x1="10"
          y1="18"
          x2="290"
          y2="18"
          stroke="var(--color-rule)"
          strokeWidth="1"
          strokeDasharray="4 4"
        />
        {path ? <path d={path} fill="none" stroke={color} strokeWidth="2.6" /> : null}
        {coords
          .filter((c) => c.imputed)
          .map((c) => (
            <circle
              key={`imp-${c.index}-${parameter}`}
              cx={c.x}
              cy={c.y}
              r="3.8"
              fill="var(--color-surface)"
              stroke="#6D28D9"
              strokeWidth="2.2"
            />
          ))}
      </svg>
      <p className="mt-2 font-mono text-xs tabular-nums text-muted">
        Min {min.toFixed(1)} · Max {max.toFixed(1)} {parameterUnit(parameter)}
      </p>
    </figure>
  );
}

function ObservationTable({ points }: { points: StationSeries["points"] }) {
  return (
    <div className="sg-card-3d mt-6 overflow-x-auto">
      <table className="w-full min-w-[740px] border-collapse text-left text-xs">
        <caption className="border-b border-rule bg-surface-muted px-4 py-2.5 text-left font-bold text-muted">
          Latest 14 immutable raw observations (imputations shown in parentheses alongside raw).
        </caption>
        <thead className="bg-ink text-chart">
          <tr>
            <th scope="col" className="p-3.5">
              Timestamp (IST)
            </th>
            <th scope="col" className="p-3.5">
              T °C
            </th>
            <th scope="col" className="p-3.5">
              P hPa
            </th>
            <th scope="col" className="p-3.5">
              RH %
            </th>
            <th scope="col" className="p-3.5">
              Verdict
            </th>
            <th scope="col" className="p-3.5">
              Source
            </th>
          </tr>
        </thead>
        <tbody className="divide-y divide-rule bg-surface">
          {points.map((point) => (
            <tr key={point.ts} className="hover:bg-surface-muted">
              <th scope="row" className="whitespace-nowrap p-3.5 font-mono font-semibold">
                {formatIst(point.ts)}
              </th>
              <td className="tabular-nums p-3.5 font-mono">
                {renderValue(point.t_c, point.imputed_t_c)}
              </td>
              <td className="tabular-nums p-3.5 font-mono">
                {renderValue(point.p_hpa, point.imputed_p_hpa)}
              </td>
              <td className="tabular-nums p-3.5 font-mono">
                {renderValue(point.rh_pct, point.imputed_rh_pct)}
              </td>
              <td className="p-3.5 font-bold uppercase">
                {point.verdict_class?.replaceAll("_", " ") ?? "—"}
              </td>
              <td className="p-3.5 text-muted">
                {point.source}
                {point.simulated ? " · Simulated" : ""}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function renderValue(raw: number | null | undefined, imputed: number | null | undefined): string {
  if (typeof raw === "number") {
    return `${raw.toFixed(1)}${typeof imputed === "number" ? ` (imp ${imputed.toFixed(1)})` : ""}`;
  }
  return typeof imputed === "number" ? `Missing (imp ${imputed.toFixed(1)})` : "Missing";
}
