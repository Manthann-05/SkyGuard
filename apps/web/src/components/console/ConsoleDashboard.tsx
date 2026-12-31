"use client";

import dynamic from "next/dynamic";
import Link from "next/link";
import { useState } from "react";
import { LiveFeedStrip } from "@/components/LiveFeedStrip";
import { DataSourceBadge, StatusBadge } from "@/components/ui/StatusBadge";
import type { Alert, HealthStatus, ModelInfo, Station } from "@/lib/api";
import { formatIst } from "@/lib/format";
import { useApiResource } from "@/lib/useApiResource";

const SynopticField3D = dynamic(
  () => import("@/components/scenes/SynopticField3D").then((m) => m.SynopticField3D),
  {
    ssr: false,
    loading: () => (
      <div className="flex h-[320px] items-center justify-center rounded-[12px] bg-surface-muted text-sm font-semibold text-muted">
        Loading 3D station relief…
      </div>
    ),
  },
);

type TriageState = "open" | "acknowledged" | "confirmed" | "rejected";
type SeverityFilter = "all" | "critical" | "warning" | "info";

function getMetricF1(metrics: Record<string, unknown>, split: string): number | undefined {
  const splitMetrics = metrics[split];
  if (typeof splitMetrics !== "object" || splitMetrics === null || !("f1" in splitMetrics)) {
    return undefined;
  }
  return typeof splitMetrics.f1 === "number" ? splitMetrics.f1 : undefined;
}

function getMetricRecall(metrics: Record<string, unknown>, split: string): number | undefined {
  const splitMetrics = metrics[split];
  if (typeof splitMetrics !== "object" || splitMetrics === null || !("recall" in splitMetrics)) {
    return undefined;
  }
  return typeof splitMetrics.recall === "number" ? splitMetrics.recall : undefined;
}

function verdictKind(verdictClass: string): "fault" | "weather" | "warn" | "info" {
  if (verdictClass === "weather_event") return "weather";
  if (verdictClass === "uncertain") return "warn";
  if (verdictClass === "normal") return "info";
  return "fault";
}

export function ConsoleDashboard() {
  const stations = useApiResource<Station[]>("/stations?limit=500");
  const alerts = useApiResource<Alert[]>("/alerts?status=open&limit=100");
  const model = useApiResource<ModelInfo>("/models/current");
  const health = useApiResource<HealthStatus>("/healthz");

  const [severityFilter, setSeverityFilter] = useState<SeverityFilter>("all");
  const [regionFilter, setRegionFilter] = useState<string>("all");
  const [triageMap, setTriageMap] = useState<Record<string, TriageState>>({});
  const [focusedStation, setFocusedStation] = useState<string>("IND-DEL-MUNG");

  const stationList = stations.status === "success" ? stations.data : [];
  const alertList = alerts.status === "success" ? alerts.data : [];
  const filteredAlerts = alertList.filter((alert) =>
    severityFilter === "all" ? true : alert.verdict.severity_level === severityFilter,
  );
  const filteredStations = stationList.filter((station) =>
    regionFilter === "all" ? true : station.region === regionFilter,
  );

  const openCount = alertList.filter((a) => (triageMap[a.id] ?? "open") === "open").length;
  const criticalCount = alertList.filter((a) => a.verdict.severity_level === "critical").length;
  const overallSource = stations.source === "live" && alerts.source === "live" ? "live" : "demo";

  const temporalRecall =
    model.status === "success"
      ? getMetricRecall(model.data.metrics, "test_temporal_2024")
      : undefined;
  const temporalF1 =
    model.status === "success" ? getMetricF1(model.data.metrics, "test_temporal_2024") : undefined;

  return (
    <div className="space-y-10">
      {/* Header */}
      <section className="flex flex-col justify-between gap-6 border-b-2 border-ink pb-8 lg:flex-row lg:items-end">
        <div>
          <div className="mb-4 flex flex-wrap items-center gap-3">
            <span className="text-xs font-bold uppercase tracking-[0.2em] text-isobar">
              Operations / Forecast Desk
            </span>
            <DataSourceBadge
              source={overallSource}
              onRetry={() => {
                stations.retry();
                alerts.retry();
                model.retry();
                health.retry();
              }}
            />
          </div>
          <h1 className="display-wdth text-5xl font-bold leading-[0.94] sm:text-7xl">
            Network Console
          </h1>
          <p className="mt-4 max-w-2xl text-base leading-7 text-muted">
            Monitor anomalies, corroborate neighbours in 3D, and triage sensor faults without
            altering immutable raw observations.
          </p>
        </div>

        <div className="sg-card-3d-sm shrink-0 bg-surface-muted px-5 py-3.5">
          <p className="text-[10px] font-bold uppercase tracking-[0.18em] text-muted">
            Display timezone
          </p>
          <p className="mt-1 font-mono text-sm font-bold tabular-nums">Asia/Kolkata · UTC+05:30</p>
        </div>
      </section>

      {/* KPI Strip */}
      <section aria-label="Network summary" className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <KpiCard
          label="AWS Stations"
          value={stationList.length}
          accent="border-isobar"
          detail={`${new Set(stationList.map((s) => s.region)).size} climate regimes`}
        />
        <KpiCard
          label="Active Alerts"
          value={openCount}
          accent="border-warm-front"
          detail={`${criticalCount} critical priority`}
        />
        <KpiCard
          label="Cascade Engine"
          value={
            model.status === "success" && model.data.status === "l0_l5_active" ? "L0–L5" : "L0–L4"
          }
          accent="border-occluded"
          detail={model.status === "success" ? model.data.model_version : "Initializing"}
        />
        <KpiCard
          label="Backend Link"
          value={
            health.status === "success" ? (health.data.status === "ok" ? "Live" : "Demo") : "Demo"
          }
          accent="border-clear"
          detail={
            health.status === "success"
              ? `DB: ${health.data.database}`
              : "Synthetic snapshot active"
          }
        />
      </section>

      {/* 3D Relief + Benchmark Overview */}
      <section className="grid gap-6 xl:grid-cols-[minmax(0,1.45fr)_minmax(300px,0.55fr)]">
        <div className="sg-stage-frame p-3 sm:p-4">
          <div className="mb-2 flex flex-wrap items-center justify-between gap-2 px-1">
            <div>
              <p className="text-[10px] font-bold uppercase tracking-[0.18em] text-isobar">
                Interactive 3D Spatial Corroboration
              </p>
              <h2 className="display-wdth text-xl font-bold">Focus: {focusedStation}</h2>
            </div>
            <Link
              href={`/stations/${encodeURIComponent(focusedStation)}`}
              className="inline-flex min-h-9 items-center rounded-[6px] border-2 border-ink bg-surface px-3 text-xs font-bold hover:bg-chart"
            >
              Inspect station →
            </Link>
          </div>
          <SynopticField3D
            stations={stationList}
            faultStationId={focusedStation}
            heightClass="h-[300px] sm:h-[360px]"
          />
          <p className="mt-2 px-1 text-xs font-medium text-muted">
            Tower height scales with station elevation. Select any alert below to shift spatial
            witness links.
          </p>
        </div>

        <aside className="flex flex-col gap-5">
          <div className="sg-card-3d p-5">
            <p className="text-[10px] font-bold uppercase tracking-[0.18em] text-occluded">
              Honest Offline Evaluation
            </p>
            <h2 className="display-wdth mt-1 text-2xl font-bold">Phase 4 Metrics</h2>
            <p className="mt-1 text-xs font-semibold text-muted">
              Simulated benchmark · 2024 temporal split
            </p>
            <div className="mt-5 grid grid-cols-2 gap-3">
              <div className="rounded-[8px] border-2 border-ink bg-surface-muted p-3.5">
                <p className="font-mono text-2xl font-bold tabular-nums text-clear">
                  {temporalRecall === undefined ? "—" : `${(temporalRecall * 100).toFixed(1)}%`}
                </p>
                <p className="mt-0.5 text-[11px] font-bold uppercase tracking-wider text-muted">
                  Event Recall
                </p>
              </div>
              <div className="rounded-[8px] border-2 border-ink bg-surface-muted p-3.5">
                <p className="font-mono text-2xl font-bold tabular-nums text-isobar">
                  {temporalF1 === undefined ? "—" : temporalF1.toFixed(3)}
                </p>
                <p className="mt-0.5 text-[11px] font-bold uppercase tracking-wider text-muted">
                  Event F1
                </p>
              </div>
            </div>
            <p className="mt-4 text-xs leading-5 text-muted">
              Low precision is tracked honestly in <span className="font-mono">model-card.md</span>{" "}
              while L1 frozen rules are tuned for real-station archives.
            </p>
          </div>

          <div className="sg-card-3d bg-ink p-5 text-chart">
            <p className="text-[10px] font-bold uppercase tracking-[0.18em] text-chart/70">
              Interactive Diagnostics
            </p>
            <h2 className="display-wdth mt-1 text-2xl font-bold">Try Browser ML</h2>
            <p className="mt-2 text-sm leading-6 text-chart/80">
              Inject spikes, step bias, or frozen readings into the exported ONNX L3 autoencoder
              running directly in WebAssembly.
            </p>
            <Link
              href="/lab"
              className="mt-4 inline-flex min-h-11 items-center rounded-[6px] border-2 border-chart bg-warm-front px-4 text-sm font-bold text-white shadow-[3px_3px_0_0_#f6f5f0] transition-transform hover:-translate-x-0.5 hover:-translate-y-0.5"
            >
              Launch Fault Lab →
            </Link>
          </div>
        </aside>
      </section>

      {/* Alert Queue + Station Inventory */}
      <section className="grid gap-8 xl:grid-cols-[minmax(0,1.4fr)_minmax(320px,0.6fr)]">
        <div className="min-w-0">
          <div className="mb-4 flex flex-wrap items-end justify-between gap-4">
            <div>
              <p className="text-xs font-bold uppercase tracking-[0.18em] text-warm-front">
                Attention Queue
              </p>
              <h2 className="display-wdth mt-1 text-3xl font-bold">Alert Triage</h2>
            </div>
            <div className="flex flex-wrap gap-1.5" role="group" aria-label="Filter by severity">
              {(["all", "critical", "warning", "info"] as const).map((lvl) => (
                <button
                  key={lvl}
                  type="button"
                  onClick={() => setSeverityFilter(lvl)}
                  aria-pressed={severityFilter === lvl}
                  className={`min-h-9 rounded-[6px] border-2 border-ink px-3 text-xs font-bold uppercase tracking-wider ${
                    severityFilter === lvl
                      ? "bg-ink text-chart"
                      : "bg-surface text-ink hover:bg-surface-muted"
                  }`}
                >
                  {lvl}
                </button>
              ))}
            </div>
          </div>

          <div className="space-y-4">
            {filteredAlerts.map((alert) => {
              const triage = triageMap[alert.id] ?? "open";
              const isFocused = focusedStation === alert.verdict.station_id;
              return (
                <article
                  key={alert.id}
                  className={`sg-card-3d p-5 transition-colors ${
                    isFocused ? "border-isobar" : "border-ink"
                  }`}
                >
                  <div className="flex flex-wrap items-start justify-between gap-3">
                    <div>
                      <div className="flex flex-wrap items-center gap-2">
                        <Link
                          href={`/stations/${encodeURIComponent(alert.verdict.station_id)}`}
                          className="display-wdth text-xl font-bold text-isobar underline decoration-2 underline-offset-4"
                        >
                          {alert.verdict.station_id}
                        </Link>
                        <StatusBadge
                          kind={verdictKind(alert.verdict.class)}
                          label={alert.verdict.class.replaceAll("_", " ")}
                        />
                        {alert.verdict.simulated ? (
                          <span className="rounded-[4px] border border-occluded px-1.5 py-0.5 text-[10px] font-bold uppercase text-occluded">
                            Simulated
                          </span>
                        ) : null}
                      </div>
                      <p className="mt-1.5 text-xs font-bold uppercase tracking-wider text-muted">
                        Severity: {alert.verdict.severity_level} · Channels:{" "}
                        {alert.verdict.parameters.join(", ") || "station"} · Confidence:{" "}
                        {(alert.verdict.confidence * 100).toFixed(0)}%
                      </p>
                    </div>
                    <button
                      type="button"
                      onClick={() => setFocusedStation(alert.verdict.station_id)}
                      className="min-h-9 rounded-[6px] border-2 border-ink bg-surface-muted px-3 text-xs font-bold hover:bg-chart"
                    >
                      {isFocused ? "Focused in 3D" : "Focus in 3D"}
                    </button>
                  </div>

                  <p className="mt-3 text-sm leading-6 text-ink">{alert.verdict.explanation}</p>

                  <div className="mt-4 flex flex-wrap items-center justify-between gap-3 border-t border-rule pt-3">
                    <span className="font-mono text-xs tabular-nums text-muted">
                      {formatIst(alert.opened_at)} IST · Triage:{" "}
                      <strong className="uppercase text-ink">{triage}</strong>
                    </span>
                    <div className="flex flex-wrap gap-1.5">
                      {(
                        [
                          ["acknowledged", "Ack"],
                          ["confirmed", "Confirm fault"],
                          ["rejected", "False alarm"],
                        ] as const
                      ).map(([nextState, label]) => (
                        <button
                          key={nextState}
                          type="button"
                          onClick={() =>
                            setTriageMap((prev) => ({ ...prev, [alert.id]: nextState }))
                          }
                          aria-pressed={triage === nextState}
                          className={`min-h-8 rounded-[5px] border-2 border-ink px-2.5 text-[11px] font-bold ${
                            triage === nextState
                              ? "bg-clear text-white"
                              : "bg-surface text-ink hover:bg-surface-muted"
                          }`}
                        >
                          {label}
                        </button>
                      ))}
                    </div>
                  </div>
                </article>
              );
            })}
          </div>
        </div>

        {/* Station Directory */}
        <aside>
          <div className="mb-4">
            <p className="text-xs font-bold uppercase tracking-[0.18em] text-isobar">Inventory</p>
            <h2 className="display-wdth mt-1 text-3xl font-bold">Stations</h2>
            <div className="mt-3 flex flex-wrap gap-1.5" role="group" aria-label="Filter by region">
              {["all", "plains", "coast", "desert", "hills"].map((reg) => (
                <button
                  key={reg}
                  type="button"
                  onClick={() => setRegionFilter(reg)}
                  aria-pressed={regionFilter === reg}
                  className={`min-h-8 rounded-[5px] border-2 border-ink px-2.5 text-[11px] font-bold uppercase ${
                    regionFilter === reg
                      ? "bg-isobar text-white"
                      : "bg-surface text-ink hover:bg-surface-muted"
                  }`}
                >
                  {reg}
                </button>
              ))}
            </div>
          </div>

          <ul className="sg-card-3d divide-y-2 divide-rule overflow-hidden">
            {filteredStations.map((station) => (
              <li
                key={station.id}
                className="flex items-center justify-between gap-3 px-4 py-3.5 hover:bg-surface-muted"
              >
                <div className="min-w-0">
                  <p className="truncate text-sm font-bold">{station.name}</p>
                  <p className="truncate font-mono text-[11px] text-muted">
                    {station.id} · {station.elevation_m}m · {station.region ?? "india"}
                  </p>
                </div>
                <Link
                  href={`/stations/${encodeURIComponent(station.id)}`}
                  className="inline-flex min-h-9 shrink-0 items-center rounded-[5px] border-2 border-ink bg-chart px-2.5 text-xs font-bold hover:bg-isobar hover:text-white"
                >
                  View
                </Link>
              </li>
            ))}
          </ul>
        </aside>
      </section>

      {/* Live Stream */}
      <section aria-labelledby="live-feed-heading" className="border-t-2 border-ink pt-8">
        <p className="text-xs font-bold uppercase tracking-[0.18em] text-isobar">Live Transport</p>
        <h2 id="live-feed-heading" className="display-wdth mt-1 text-3xl font-bold">
          Verdict Stream
        </h2>
        <LiveFeedStrip />
      </section>
    </div>
  );
}

function KpiCard({
  label,
  value,
  detail,
  accent,
}: {
  label: string;
  value: string | number;
  detail: string;
  accent: string;
}) {
  return (
    <article
      className={`sg-card-3d flex min-h-36 flex-col justify-between border-t-8 p-5 ${accent}`}
    >
      <h2 className="text-[11px] font-bold uppercase tracking-[0.16em] text-muted">{label}</h2>
      <p className="display-wdth tabular-nums text-4xl font-bold sm:text-5xl">{value}</p>
      <p className="truncate text-xs font-semibold text-muted">{detail}</p>
    </article>
  );
}
