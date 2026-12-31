"use client";

import Link from "next/link";
import { ErrorState, LoadingState } from "@/components/ResourceState";
import { LiveFeedStrip } from "@/components/LiveFeedStrip";
import { SimulatedBadge } from "@/components/SimulatedBadge";
import { useApiResource } from "@/lib/useApiResource";
import type { Alert, HealthStatus, ModelInfo, Station } from "@/lib/api";
import { formatIst } from "@/lib/format";

function MetricValue({
  loading,
  error,
  value,
  label,
}: {
  loading: boolean;
  error?: string;
  value?: string | number;
  label: string;
}) {
  if (loading) return <span className="text-sm text-ink/70">Loading…</span>;
  if (error) return <span className="text-sm text-warm-front">Unavailable</span>;
  return (
    <span
      className="tabular-nums text-3xl font-bold tracking-tight"
      aria-label={`${label}: ${value}`}
    >
      {value ?? "—"}
    </span>
  );
}

function severityClasses(severity: Alert["verdict"]["severity_level"]): string {
  if (severity === "critical") return "border-warm-front bg-warm-front text-white";
  if (severity === "warning") return "border-isobar bg-isobar text-white";
  return "border-ink bg-chart text-ink";
}

export function ConsoleDashboard() {
  const stations = useApiResource<Station[]>("/stations?limit=500");
  const alerts = useApiResource<Alert[]>("/alerts?status=open&limit=100");
  const model = useApiResource<ModelInfo>("/models/current");
  const health = useApiResource<HealthStatus>("/healthz");

  const temporalF1 =
    model.status === "success" ? getMetricF1(model.data.metrics, "test_temporal_2024") : undefined;
  const spatialF1 =
    model.status === "success"
      ? getMetricF1(model.data.metrics, "test_spatial_held_out_2024")
      : undefined;

  return (
    <div className="space-y-8">
      <section className="flex flex-col justify-between gap-5 border-b-2 border-ink pb-7 md:flex-row md:items-end">
        <div>
          <p className="mb-3 text-xs font-bold uppercase tracking-[0.18em] text-isobar">
            Operations / Forecast desk
          </p>
          <h1 className="display-wdth text-4xl font-bold tracking-tight sm:text-6xl">
            Network console
          </h1>
          <p className="mt-3 max-w-2xl text-sm leading-6 text-ink/75 sm:text-base">
            Review incoming station verdicts, network connectivity, and sensor trust signals.
            Readings remain immutable; any replacement estimate is shown separately.
          </p>
        </div>
        <div className="border-l-4 border-clear pl-4">
          <p className="text-xs font-semibold uppercase tracking-wider text-ink/65">
            Display timezone
          </p>
          <p className="tabular-nums mt-1 text-sm font-bold">Asia/Kolkata · UTC+05:30</p>
        </div>
      </section>

      <section aria-label="Network summary" className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        <SummaryCard
          label="Registered stations"
          loading={stations.status === "loading"}
          error={stations.status === "error"}
          value={stations.status === "success" ? stations.data.length : undefined}
          detail="Station records in this API"
        />
        <SummaryCard
          label="Open alerts"
          loading={alerts.status === "loading"}
          error={alerts.status === "error"}
          value={alerts.status === "success" ? alerts.data.length : undefined}
          detail="Latest 100 open alerts"
        />
        <SummaryCard
          label="Detection engine"
          loading={model.status === "loading"}
          error={model.status === "error"}
          value={
            model.status === "success"
              ? model.data.status === "l0_l5_active"
                ? "L0–L5 active"
                : "Fallback"
              : undefined
          }
          detail={model.status === "success" ? model.data.model_version : "Model status"}
        />
        <SummaryCard
          label="API / database"
          loading={health.status === "loading"}
          error={health.status === "error"}
          value={
            health.status === "success"
              ? `${health.data.status} / ${health.data.database}`
              : undefined
          }
          detail={
            health.status === "success" ? `Checked ${formatIst(health.data.ts)}` : "Service health"
          }
        />
      </section>

      <section className="grid gap-6 xl:grid-cols-[minmax(0,1.35fr)_minmax(300px,0.65fr)]">
        <div className="min-w-0">
          <div className="mb-3 flex items-end justify-between gap-3">
            <div>
              <p className="text-xs font-bold uppercase tracking-[0.15em] text-isobar">
                Attention queue
              </p>
              <h2 className="mt-1 text-2xl font-bold">Latest open alerts</h2>
            </div>
            <Link
              href="/health"
              className="min-h-11 content-center text-sm font-semibold text-isobar underline underline-offset-4 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-isobar"
            >
              Sensor health
            </Link>
          </div>
          {alerts.status === "loading" ? (
            <LoadingState label="open alerts" />
          ) : alerts.status === "error" ? (
            <ErrorState message={alerts.message} onRetry={alerts.retry} />
          ) : alerts.data.length === 0 ? (
            <p className="border border-ink/40 bg-chart p-5 text-sm text-ink/75">
              No open alerts were returned by the API.
            </p>
          ) : (
            <ul className="divide-y-2 divide-ink/20 border-2 border-ink bg-chart">
              {alerts.data.slice(0, 8).map((alert) => (
                <li key={alert.id} className="p-4 sm:p-5">
                  <div className="flex flex-wrap items-start justify-between gap-3">
                    <div className="min-w-0">
                      <Link
                        href={`/stations/${encodeURIComponent(alert.verdict.station_id)}`}
                        className="font-bold text-isobar underline decoration-1 underline-offset-4 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-isobar"
                      >
                        {alert.verdict.station_id}
                      </Link>
                      <p className="mt-1 text-sm font-semibold">
                        {humanize(alert.verdict.class)} ·{" "}
                        {alert.verdict.parameters.join(", ") || "Station"}
                      </p>
                    </div>
                    <span
                      className={`inline-flex min-h-8 items-center border px-2 text-[11px] font-bold uppercase tracking-wider ${severityClasses(alert.verdict.severity_level)}`}
                    >
                      {alert.verdict.severity_level}
                    </span>
                  </div>
                  <p className="mt-2 text-sm leading-6 text-ink/80">{alert.verdict.explanation}</p>
                  <div className="mt-3 flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-ink/65">
                    <span>{formatIst(alert.opened_at)} IST</span>
                    <span>Confidence {(alert.verdict.confidence * 100).toFixed(0)}%</span>
                    {alert.verdict.simulated ? (
                      <span className="border border-occluded px-1.5 py-0.5 font-semibold text-occluded">
                        Simulated
                      </span>
                    ) : null}
                  </div>
                </li>
              ))}
            </ul>
          )}
        </div>

        <aside className="space-y-6">
          <section aria-labelledby="station-list-title">
            <p className="text-xs font-bold uppercase tracking-[0.15em] text-isobar">
              Network inventory
            </p>
            <h2 id="station-list-title" className="mt-1 text-2xl font-bold">
              Stations
            </h2>
            {stations.status === "loading" ? (
              <div className="mt-3">
                <LoadingState label="station inventory" />
              </div>
            ) : stations.status === "error" ? (
              <div className="mt-3">
                <ErrorState message={stations.message} onRetry={stations.retry} />
              </div>
            ) : stations.data.length === 0 ? (
              <p className="mt-3 border border-ink/40 bg-chart p-4 text-sm text-ink/75">
                No stations are registered yet.
              </p>
            ) : (
              <>
                <ul className="mt-3 divide-y divide-ink/20 border-y border-ink/40">
                  {stations.data.slice(0, 8).map((station) => (
                    <li key={station.id} className="flex items-center justify-between gap-3 py-3">
                      <div className="min-w-0">
                        <p className="truncate text-sm font-bold">{station.name}</p>
                        <p className="truncate text-xs text-ink/65">
                          {station.id} · {station.region ?? "Region not provided"}
                        </p>
                        {station.simulated ? (
                          <span className="mt-1 inline-flex">
                            <SimulatedBadge />
                          </span>
                        ) : null}
                      </div>
                      <Link
                        href={`/stations/${encodeURIComponent(station.id)}`}
                        className="min-h-11 shrink-0 content-center px-2 text-xs font-semibold text-isobar underline underline-offset-4 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-isobar"
                      >
                        Details
                      </Link>
                    </li>
                  ))}
                </ul>
                {stations.data.length > 8 ? (
                  <p className="mt-2 text-xs text-ink/70">
                    Showing 8 of {stations.data.length} stations. Open{" "}
                    <Link href="/replay" className="font-semibold text-isobar underline">
                      Replay
                    </Link>{" "}
                    to browse the full list.
                  </p>
                ) : null}
              </>
            )}
          </section>

          <section aria-labelledby="benchmark-title" className="border-2 border-ink bg-chart p-4">
            <p className="text-xs font-bold uppercase tracking-[0.15em] text-occluded">
              Offline evaluation
            </p>
            <h2 id="benchmark-title" className="mt-1 text-lg font-bold">
              Phase 4 event F1
            </h2>
            {model.status === "loading" ? (
              <p className="mt-3 text-sm text-ink/70">Loading measured report…</p>
            ) : model.status === "error" ? (
              <p className="mt-3 text-sm text-warm-front">{model.message}</p>
            ) : (
              <>
                <p className="mt-1 text-xs text-ink/70">
                  {model.data.metrics.simulated === true
                    ? "Simulated evaluation"
                    : "Evaluation report"}
                  {" · "}
                  {model.data.metrics.data_mode === "simulated"
                    ? "not live performance"
                    : "reported data"}
                </p>
                <div className="mt-4 grid grid-cols-2 gap-3">
                  <MetricReadout label="Temporal 2024" value={temporalF1} />
                  <MetricReadout label="Held-out stations" value={spatialF1} />
                </div>
              </>
            )}
          </section>
        </aside>
      </section>

      <section aria-labelledby="live-feed-title" className="border-t-2 border-ink pt-6">
        <p className="text-xs font-bold uppercase tracking-[0.15em] text-isobar">Live transport</p>
        <h2 id="live-feed-title" className="mt-1 text-2xl font-bold">
          Verdict stream
        </h2>
        <LiveFeedStrip />
      </section>
    </div>
  );
}

function SummaryCard({
  label,
  value,
  detail,
  loading,
  error,
}: {
  label: string;
  value?: string | number;
  detail: string;
  loading: boolean;
  error: boolean;
}) {
  return (
    <article className="flex min-h-32 flex-col justify-between border-2 border-ink bg-chart p-4">
      <h2 className="text-xs font-bold uppercase tracking-[0.12em] text-ink/70">{label}</h2>
      <MetricValue
        loading={loading}
        error={error ? label : undefined}
        value={value}
        label={label}
      />
      <p className="truncate text-xs text-ink/65">{detail}</p>
    </article>
  );
}

function MetricReadout({ label, value }: { label: string; value?: number }) {
  return (
    <div className="border-l-2 border-occluded pl-3">
      <p className="tabular-nums text-xl font-bold">
        {value === undefined ? "—" : value.toFixed(3)}
      </p>
      <p className="text-xs text-ink/70">{label}</p>
    </div>
  );
}

function humanize(value: string): string {
  return value.replaceAll("_", " ");
}

function getMetricF1(metrics: Record<string, unknown>, split: string): number | undefined {
  const splitMetrics = metrics[split];
  if (typeof splitMetrics !== "object" || splitMetrics === null || !("f1" in splitMetrics)) {
    return undefined;
  }
  return typeof splitMetrics.f1 === "number" ? splitMetrics.f1 : undefined;
}
