"use client";

import Link from "next/link";
import { ErrorState, LoadingState } from "@/components/ResourceState";
import { SimulatedBadge } from "@/components/SimulatedBadge";
import { useApiResource } from "@/lib/useApiResource";
import type { SensorHealth, Station } from "@/lib/api";
import { formatParameter, parameterUnit } from "@/lib/format";

export function SensorHealthQueue() {
  const health = useApiResource<SensorHealth[]>("/health/sensors?limit=1000");
  const stations = useApiResource<Station[]>("/stations?limit=500");

  const stationNames = new Map(
    stations.status === "success" ? stations.data.map((station) => [station.id, station.name]) : [],
  );
  const ranked =
    health.status === "success"
      ? [...health.data].sort((a, b) => a.score - b.score || b.day.localeCompare(a.day))
      : [];

  return (
    <div className="space-y-8">
      <header className="border-b-2 border-ink pb-7">
        <p className="text-xs font-bold uppercase tracking-[0.16em] text-clear">
          Maintenance / Sensor health
        </p>
        <h1 className="display-wdth mt-2 text-4xl font-bold tracking-tight sm:text-6xl">
          Health queue
        </h1>
        <p className="mt-3 max-w-2xl text-sm leading-6 text-ink/75">
          Daily health snapshots reported by the inference worker, ordered from lowest score to
          highest. A missing snapshot is not interpreted as a healthy sensor.
        </p>
      </header>

      <section aria-label="Health queue totals" className="grid gap-3 sm:grid-cols-3">
        <Summary
          label="Sensor snapshots"
          value={health.status === "success" ? ranked.length : undefined}
        />
        <Summary
          label="Stations represented"
          value={
            health.status === "success"
              ? new Set(health.data.map((item) => item.station_id)).size
              : undefined
          }
        />
        <Summary
          label="Below 70 / 100"
          value={
            health.status === "success"
              ? ranked.filter((item) => item.score < 70).length
              : undefined
          }
        />
      </section>

      <section aria-labelledby="queue-table-heading">
        <div className="mb-3">
          <p className="text-xs font-bold uppercase tracking-[0.15em] text-isobar">
            Reported snapshots
          </p>
          <h2 id="queue-table-heading" className="mt-1 text-2xl font-bold">
            Prioritized sensors
          </h2>
        </div>
        {health.status === "loading" ? (
          <LoadingState label="sensor health snapshots" />
        ) : health.status === "error" ? (
          <ErrorState message={health.message} onRetry={health.retry} />
        ) : ranked.length === 0 ? (
          <div className="border border-ink/40 bg-chart p-5">
            <p className="font-semibold">No sensor health snapshots are available.</p>
            <p className="mt-1 text-sm text-ink/70">
              The worker writes daily snapshots after a station has enough history to fit its
              temporal baseline.
            </p>
          </div>
        ) : (
          <div className="overflow-x-auto border-2 border-ink">
            <table className="w-full min-w-[780px] border-collapse text-left text-sm">
              <caption className="bg-chart px-3 py-2 text-left text-xs text-ink/70">
                Sorted by lowest health score. Dates are UTC calendar days.
              </caption>
              <thead className="bg-ink text-chart">
                <tr>
                  <th scope="col" className="p-3">
                    Station
                  </th>
                  <th scope="col" className="p-3">
                    Sensor
                  </th>
                  <th scope="col" className="p-3">
                    Health
                  </th>
                  <th scope="col" className="p-3">
                    Drift / day
                  </th>
                  <th scope="col" className="p-3">
                    Out-of-tolerance estimate
                  </th>
                  <th scope="col" className="p-3">
                    Snapshot day
                  </th>
                </tr>
              </thead>
              <tbody className="divide-y divide-ink/20 bg-chart">
                {ranked.map((item) => (
                  <tr key={`${item.station_id}-${item.parameter}-${item.day}`}>
                    <th scope="row" className="p-3">
                      <Link
                        href={`/stations/${encodeURIComponent(item.station_id)}`}
                        className="font-semibold text-isobar underline underline-offset-4 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-isobar"
                      >
                        {stationNames.get(item.station_id) ?? item.station_id}
                      </Link>
                      <span className="mt-1 block text-xs font-normal text-ink/65">
                        {item.station_id}
                      </span>
                      {item.simulated ? (
                        <span className="mt-1 inline-flex">
                          <SimulatedBadge />
                        </span>
                      ) : null}
                    </th>
                    <td className="p-3">
                      {formatParameter(item.parameter)}
                      <span className="ml-1 text-xs text-ink/65">
                        {parameterUnit(item.parameter)}
                      </span>
                    </td>
                    <td className="p-3">
                      <HealthScore score={item.score} />
                    </td>
                    <td className="tabular-nums p-3">
                      {item.drift_rate === null || item.drift_rate === undefined
                        ? "Not reported"
                        : `${item.drift_rate.toFixed(3)} ${parameterUnit(item.parameter)}/day`}
                    </td>
                    <td className="p-3 text-xs">
                      {item.days_to_oot_low === null && item.days_to_oot_high === null
                        ? "No clear trend reported"
                        : `Low: ${formatDays(item.days_to_oot_low)} · High: ${formatDays(item.days_to_oot_high)}`}
                    </td>
                    <td className="tabular-nums p-3">{item.day}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        {stations.status === "error" ? (
          <p className="mt-3 text-xs text-warm-front" role="status">
            Station names could not be loaded; station IDs are shown instead.
          </p>
        ) : null}
      </section>
      <p className="text-xs leading-5 text-ink/65">
        Health scores are the API’s daily outputs (0–100), not a live recalculation. Lower scores
        appear first. “Not reported” and “No clear trend” indicate absent API values, not zero
        drift.
      </p>
    </div>
  );
}

function Summary({ label, value }: { label: string; value?: number }) {
  return (
    <div className="border-2 border-ink bg-chart p-4">
      <p className="text-xs font-bold uppercase tracking-[0.12em] text-ink/70">{label}</p>
      <p className="tabular-nums mt-3 text-3xl font-bold">{value ?? "—"}</p>
    </div>
  );
}

function HealthScore({ score }: { score: number }) {
  const severity = score < 70 ? "Needs review" : score < 90 ? "Monitor" : "In range";
  const classes =
    score < 70
      ? "border-warm-front text-warm-front"
      : score < 90
        ? "border-isobar text-isobar"
        : "border-clear text-clear";

  return (
    <span
      className={`inline-flex min-w-24 items-center justify-between gap-2 border-2 bg-chart px-2 py-1 ${classes}`}
    >
      <span className="tabular-nums font-bold">{score.toFixed(0)}</span>
      <span className="text-[10px] font-semibold uppercase">{severity}</span>
    </span>
  );
}

function formatDays(days: number | null | undefined): string {
  return days === null || days === undefined ? "—" : `${days} d`;
}
