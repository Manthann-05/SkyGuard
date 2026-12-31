"use client";

import dynamic from "next/dynamic";
import Link from "next/link";
import { DataSourceBadge } from "@/components/ui/StatusBadge";
import type { SensorHealth, Station } from "@/lib/api";
import { formatParameter, parameterUnit } from "@/lib/format";
import { useApiResource } from "@/lib/useApiResource";

const HealthTowers3D = dynamic(
  () => import("@/components/scenes/HealthTowers3D").then((m) => m.HealthTowers3D),
  {
    ssr: false,
    loading: () => (
      <div className="flex h-[260px] items-center justify-center rounded-[12px] bg-surface-muted text-sm font-semibold text-muted">
        Loading 3D sensor health matrix…
      </div>
    ),
  },
);

export function SensorHealthQueue() {
  const health = useApiResource<SensorHealth[]>("/health/sensors?limit=1000");
  const stations = useApiResource<Station[]>("/stations?limit=500");

  const stationNames = new Map(
    stations.status === "success" ? stations.data.map((s) => [s.id, s.name]) : [],
  );
  const ranked =
    health.status === "success"
      ? [...health.data].sort((a, b) => a.score - b.score || b.day.localeCompare(a.day))
      : [];

  return (
    <div className="space-y-10">
      <header className="flex flex-col justify-between gap-6 border-b-2 border-ink pb-8 lg:flex-row lg:items-end">
        <div>
          <div className="mb-3 flex flex-wrap items-center gap-3">
            <span className="text-xs font-bold uppercase tracking-[0.2em] text-clear">
              Maintenance / CUSUM Drift
            </span>
            <DataSourceBadge
              source={health.source}
              onRetry={() => {
                health.retry();
                stations.retry();
              }}
            />
          </div>
          <h1 className="display-wdth text-5xl font-bold leading-[0.94] sm:text-7xl">
            Health Queue
          </h1>
          <p className="mt-4 max-w-2xl text-base leading-7 text-muted">
            Prioritized daily sensor health scores (0–100) computed from fault rate, residual bias,
            noise ratio, and two-sided CUSUM drift slope.
          </p>
        </div>
        <div className="grid grid-cols-3 gap-3">
          <MiniStat label="Sensors" value={ranked.length} />
          <MiniStat
            label="Critical"
            value={ranked.filter((i) => i.score < 70).length}
            tone="text-warm-front"
          />
          <MiniStat
            label="Healthy"
            value={ranked.filter((i) => i.score >= 90).length}
            tone="text-clear"
          />
        </div>
      </header>

      {/* 3D Matrix */}
      <section className="sg-stage-frame p-4">
        <div className="mb-2 flex flex-wrap items-center justify-between gap-2 px-1">
          <h2 className="display-wdth text-xl font-bold">3D Network Health Matrix</h2>
          <p className="text-xs font-semibold text-muted">
            <span className="text-warm-front">■</span> &lt;70 Review ·{" "}
            <span className="text-isobar">■</span> 70–89 Monitor ·{" "}
            <span className="text-clear">■</span> 90+ In range
          </p>
        </div>
        <HealthTowers3D items={ranked} />
      </section>

      {/* Maintenance Table */}
      <section aria-labelledby="queue-table-heading">
        <h2 id="queue-table-heading" className="display-wdth mb-4 text-3xl font-bold">
          Prioritized Service Table
        </h2>
        <div className="sg-card-3d overflow-x-auto">
          <table className="w-full min-w-[780px] border-collapse text-left text-sm">
            <caption className="border-b border-rule bg-surface-muted px-4 py-2.5 text-left text-xs font-bold text-muted">
              Sorted lowest health score first. Out-of-tolerance ranges only appear when linear
              drift is statistically clear (|t| ≥ 2.5).
            </caption>
            <thead className="bg-ink text-chart">
              <tr>
                <th scope="col" className="p-4">
                  Station
                </th>
                <th scope="col" className="p-4">
                  Sensor
                </th>
                <th scope="col" className="p-4">
                  Health
                </th>
                <th scope="col" className="p-4">
                  Drift / day
                </th>
                <th scope="col" className="p-4">
                  Days to OOT
                </th>
                <th scope="col" className="p-4">
                  Snapshot day
                </th>
              </tr>
            </thead>
            <tbody className="divide-y divide-rule bg-surface">
              {ranked.map((item) => (
                <tr
                  key={`${item.station_id}-${item.parameter}-${item.day}`}
                  className="hover:bg-surface-muted"
                >
                  <th scope="row" className="p-4">
                    <Link
                      href={`/stations/${encodeURIComponent(item.station_id)}`}
                      className="font-bold text-isobar underline decoration-2 underline-offset-4"
                    >
                      {stationNames.get(item.station_id) ?? item.station_id}
                    </Link>
                    <span className="mt-0.5 block font-mono text-xs font-normal text-muted">
                      {item.station_id}
                    </span>
                  </th>
                  <td className="p-4 font-semibold">
                    {formatParameter(item.parameter)}{" "}
                    <span className="font-mono text-xs text-muted">
                      ({parameterUnit(item.parameter)})
                    </span>
                  </td>
                  <td className="p-4">
                    <HealthBadge score={item.score} />
                  </td>
                  <td className="tabular-nums p-4 font-mono text-xs">
                    {item.drift_rate === null || item.drift_rate === undefined
                      ? "—"
                      : `${item.drift_rate.toFixed(3)} ${parameterUnit(item.parameter)}/d`}
                  </td>
                  <td className="p-4 font-mono text-xs">
                    {item.days_to_oot_low === null && item.days_to_oot_high === null
                      ? "No clear trend"
                      : `${item.days_to_oot_low ?? "—"}–${item.days_to_oot_high ?? "—"} d`}
                  </td>
                  <td className="tabular-nums p-4 font-mono text-xs text-muted">{item.day}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
}

function MiniStat({
  label,
  value,
  tone = "text-ink",
}: {
  label: string;
  value: number;
  tone?: string;
}) {
  return (
    <div className="sg-card-3d-sm px-4 py-3 text-center">
      <p className={`display-wdth tabular-nums text-2xl font-bold ${tone}`}>{value}</p>
      <p className="text-[10px] font-bold uppercase tracking-wider text-muted">{label}</p>
    </div>
  );
}

function HealthBadge({ score }: { score: number }) {
  const label = score < 70 ? "Service" : score < 90 ? "Monitor" : "Healthy";
  const cls =
    score < 70
      ? "border-ink bg-warm-front text-white"
      : score < 90
        ? "border-ink bg-isobar text-white"
        : "border-ink bg-clear text-white";
  return (
    <span
      className={`inline-flex min-w-28 items-center justify-between gap-2 rounded-[5px] border-2 px-2.5 py-1 text-xs font-bold ${cls}`}
    >
      <span className="tabular-nums font-mono">{score.toFixed(0)}</span>
      <span className="uppercase">{label}</span>
    </span>
  );
}
