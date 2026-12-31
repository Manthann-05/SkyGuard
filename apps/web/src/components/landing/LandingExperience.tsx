"use client";

import dynamic from "next/dynamic";
import Link from "next/link";
import { useEffect, useState } from "react";
import { DataSourceBadge } from "@/components/ui/StatusBadge";
import { BrandMark } from "@/components/ui/BrandMark";
import { ThemeToggle } from "@/components/ui/ThemeControl";
import type { Station } from "@/lib/api";
import { useApiResource } from "@/lib/useApiResource";

const StevensonScreen3D = dynamic(
  () => import("@/components/scenes/StevensonScreen3D").then((m) => m.StevensonScreen3D),
  { ssr: false, loading: () => <ScenePlaceholder label="Loading 3D Stevenson screen…" /> },
);

const SynopticField3D = dynamic(
  () => import("@/components/scenes/SynopticField3D").then((m) => m.SynopticField3D),
  { ssr: false, loading: () => <ScenePlaceholder label="Loading 3D synoptic relief…" /> },
);

function ScenePlaceholder({ label }: { label: string }) {
  return (
    <div className="flex h-[360px] w-full items-center justify-center rounded-[12px] bg-surface-muted text-sm font-semibold text-muted sm:h-[460px]">
      {label}
    </div>
  );
}

const CASCADE_CHAPTERS = [
  ["L0", "Ingest", "Schema, order, duplicates, sentinels, and unit mix-ups.", "bg-ink text-white"],
  [
    "L1",
    "Physics",
    "Elevation pressure bounds, dew point sanity, monsoon RH guard.",
    "bg-isobar text-white",
  ],
  [
    "L2",
    "Temporal",
    "Annual, 24 h, and 12 h tropical pressure tide harmonics.",
    "bg-isobar text-white",
  ],
  [
    "L3",
    "Multivariate",
    "359-weight 1D Conv Autoencoder on 24 h T/P/RH windows.",
    "bg-occluded text-white",
  ],
  [
    "L4",
    "Spatial",
    "Distance & elevation-weighted neighbour residual witnesses.",
    "bg-clear text-white",
  ],
  [
    "L5",
    "Verdict",
    "Calibrated LightGBM fusion, split conformal gate & TreeSHAP.",
    "bg-warm-front text-white",
  ],
] as const;

export function LandingExperience() {
  const stations = useApiResource<Station[]>("/stations?limit=500");
  const stationData = stations.status === "success" ? stations.data : [];
  const [explodeRatio, setExplodeRatio] = useState(0);

  useEffect(() => {
    const onScroll = () => {
      const y = window.scrollY;
      // Gently explode the Stevenson screen as user scrolls into Chapter 2
      const ratio = Math.max(0, Math.min(1, (y - 120) / 560));
      setExplodeRatio(ratio);
    };
    onScroll();
    window.addEventListener("scroll", onScroll, { passive: true });
    return () => window.removeEventListener("scroll", onScroll);
  }, []);

  return (
    <div className="min-h-screen bg-chart text-ink">
      {/* Top editorial bar */}
      <header className="sticky top-0 z-40 border-b-2 border-ink bg-surface">
        <div className="mx-auto flex max-w-[1440px] flex-wrap items-center justify-between gap-4 px-5 py-4 sm:px-8">
          <Link href="/" className="flex items-center gap-3">
            <BrandMark />
            <span className="display-wdth text-xl font-bold tracking-tight">SkyGuard</span>
          </Link>
          <div className="flex flex-wrap items-center gap-1 sm:gap-2">
            <nav
              aria-label="Main navigation"
              className="flex flex-wrap items-center gap-1 sm:gap-2"
            >
              <Link
                href="/console"
                className="min-h-11 content-center rounded-[6px] px-3 text-sm font-bold hover:bg-surface-muted"
              >
                Console
              </Link>
              <Link
                href="/health"
                className="min-h-11 content-center rounded-[6px] px-3 text-sm font-bold hover:bg-surface-muted"
              >
                Health
              </Link>
              <Link
                href="/lab"
                className="min-h-11 content-center rounded-[6px] px-3 text-sm font-bold hover:bg-surface-muted"
              >
                Fault Lab
              </Link>
              <Link
                href="/replay"
                className="min-h-11 content-center rounded-[6px] px-3 text-sm font-bold hover:bg-surface-muted"
              >
                Replay
              </Link>
              <Link
                href="/console"
                className="sg-btn-shadow ml-1 inline-flex min-h-11 items-center rounded-[6px] border-2 border-ink bg-isobar px-4 text-sm font-bold text-white"
              >
                Open app →
              </Link>
            </nav>
            <ThemeToggle />
          </div>
        </div>
      </header>

      <main>
        {/* CHAPTER 1: HERO — Massive bold typography + Live 3D Stevenson Screen */}
        <section
          aria-labelledby="hero-title"
          className="mx-auto grid max-w-[1440px] items-center gap-10 px-5 pb-16 pt-10 sm:px-8 lg:min-h-[calc(100svh-80px)] lg:grid-cols-[1.1fr_0.9fr] lg:py-14"
        >
          <div className="parallax-layer-front">
            <div className="mb-5 flex flex-wrap items-center gap-3">
              <span className="inline-flex min-h-8 items-center rounded-[6px] border-2 border-ink bg-surface px-3 text-[11px] font-bold uppercase tracking-[0.16em] text-isobar">
                SIH 2026 · PS 26073 · MoES / IMD
              </span>
              <DataSourceBadge source={stations.source} onRetry={stations.retry} />
            </div>

            <h1
              id="hero-title"
              className="kinetic-heading display-wdth text-6xl font-bold leading-[0.9] tracking-tight sm:text-8xl xl:text-[6.8rem]"
            >
              52.9 °C.
              <br />
              <span className="text-warm-front">Was it real?</span>
            </h1>

            <p className="mt-7 max-w-xl text-lg font-medium leading-8 text-muted sm:text-xl">
              SkyGuard is a real-time 3D trust layer for Automatic Weather Stations. It inspects
              only <strong className="text-ink">Temperature (°C)</strong>,{" "}
              <strong className="text-ink">Pressure (hPa)</strong>, and{" "}
              <strong className="text-ink">Relative Humidity (%)</strong> to separate genuine
              weather events from faulty sensors.
            </p>

            <div className="mt-9 flex flex-wrap gap-4">
              <Link
                href="/console"
                className="sg-btn-shadow inline-flex min-h-12 items-center justify-center rounded-[8px] border-2 border-ink bg-isobar px-7 text-base font-bold text-white focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-isobar"
              >
                Launch Operations Console
              </Link>
              <Link
                href="/lab"
                className="sg-btn-shadow inline-flex min-h-12 items-center justify-center rounded-[8px] border-2 border-ink bg-surface px-7 text-base font-bold text-ink focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-isobar"
              >
                Break a Sensor (Fault Lab)
              </Link>
            </div>

            <div className="mt-10 grid max-w-xl grid-cols-3 gap-3">
              <div className="sg-card-3d-sm p-4">
                <p className="font-mono text-2xl font-bold tabular-nums sm:text-3xl">6</p>
                <p className="mt-0.5 text-xs font-bold uppercase tracking-wider text-muted">
                  AI/ML Layers
                </p>
              </div>
              <div className="sg-card-3d-sm p-4">
                <p className="font-mono text-2xl font-bold tabular-nums text-isobar sm:text-3xl">
                  {stationData.length}
                </p>
                <p className="mt-0.5 text-xs font-bold uppercase tracking-wider text-muted">
                  AWS Sites
                </p>
              </div>
              <div className="sg-card-3d-sm p-4">
                <p className="font-mono text-2xl font-bold tabular-nums text-clear sm:text-3xl">
                  &lt; 2s
                </p>
                <p className="mt-0.5 text-xs font-bold uppercase tracking-wider text-muted">
                  Alert Target
                </p>
              </div>
            </div>
          </div>

          <div className="sg-stage-frame p-3 sm:p-4">
            <StevensonScreen3D exploded={explodeRatio} />
            <div className="mt-3 flex flex-wrap items-center justify-between gap-2 px-1 text-xs font-bold uppercase tracking-wider text-muted">
              <span>Stevenson screen · T / P / RH probes</span>
              <button
                type="button"
                onClick={() => setExplodeRatio((v) => (v > 0.5 ? 0 : 1))}
                className="rounded-[5px] border-2 border-ink bg-surface px-2.5 py-1 text-[11px] font-bold text-ink hover:bg-chart"
              >
                {explodeRatio > 0.5 ? "Assemble 3D view" : "Explode sensors"}
              </button>
            </div>
          </div>
        </section>

        {/* CHAPTER 2: THE 3D FIELD — Neighbours are witnesses */}
        <section className="border-y-2 border-ink bg-surface py-20 sm:py-28">
          <div className="mx-auto grid max-w-[1440px] items-center gap-12 px-5 sm:px-8 lg:grid-cols-[0.95fr_1.05fr]">
            <div className="sg-stage-frame order-2 p-3 sm:p-4 lg:order-1">
              <SynopticField3D stations={stationData} faultStationId="IND-DEL-MUNG" />
              <div className="mt-3 flex flex-wrap items-center justify-between gap-2 px-1 text-xs font-semibold text-muted">
                <span>
                  <span className="text-warm-front">●</span> Fault outlier ·{" "}
                  <span className="text-occluded">━</span> Spatial witness links
                </span>
                <span className="uppercase tracking-wider">Simulated reconstruction</span>
              </div>
            </div>

            <div className="order-1 lg:order-2">
              <p className="text-xs font-bold uppercase tracking-[0.2em] text-occluded">
                Chapter 02 · Spatial Corroboration
              </p>
              <h2 className="display-wdth mt-3 text-4xl font-bold leading-[0.96] sm:text-6xl">
                The heat was real.
                <br />
                The reading was not.
              </h2>
              <p className="mt-6 max-w-xl text-base leading-7 text-muted sm:text-lg">
                On 29 May 2024, Mungeshpur reported 52.9 °C while nearby Delhi stations read
                45.2–49.1 °C. SkyGuard compares each station against its own harmonic baseline and
                weighs distance- and elevation-aware residuals from surrounding witnesses.
              </p>
              <div className="mt-7 grid gap-3 sm:grid-cols-2">
                <div className="sg-card-3d-sm border-warm-front p-4">
                  <p className="text-xs font-bold uppercase tracking-wider text-warm-front">
                    Single outlier
                  </p>
                  <p className="mt-1 text-sm font-semibold">
                    Flagged as <span className="font-mono">step_bias</span> with imputed 90%
                    interval stored beside raw data.
                  </p>
                </div>
                <div className="sg-card-3d-sm border-occluded p-4">
                  <p className="text-xs font-bold uppercase tracking-wider text-occluded">
                    Coherent neighbours
                  </p>
                  <p className="mt-1 text-sm font-semibold">
                    Protected as <span className="font-mono">weather_event</span> — cyclones and
                    heatwaves stay unflagged.
                  </p>
                </div>
              </div>
            </div>
          </div>
        </section>

        {/* CHAPTER 3: SIX-LAYER ARCHITECTURE */}
        <section className="mx-auto max-w-[1440px] px-5 py-20 sm:px-8 sm:py-28">
          <div className="max-w-3xl">
            <p className="text-xs font-bold uppercase tracking-[0.2em] text-isobar">
              Chapter 03 · Six-Layer Cascade
            </p>
            <h2 className="display-wdth mt-3 text-4xl font-bold leading-[0.96] sm:text-6xl">
              Cheap rules first.
              <br />
              Deep learning when physics isn&apos;t enough.
            </h2>
          </div>

          <div className="mt-12 grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
            {CASCADE_CHAPTERS.map(([code, title, desc, badgeStyle]) => (
              <article key={code} className="sg-card-3d sg-card-3d-hover flex flex-col p-6">
                <div className="flex items-center justify-between gap-2">
                  <span
                    className={`inline-flex min-h-9 items-center rounded-[6px] border-2 border-ink px-3 font-mono text-sm font-bold ${badgeStyle}`}
                  >
                    {code}
                  </span>
                  <span className="font-mono text-xs font-semibold text-muted">CASCADE</span>
                </div>
                <h3 className="display-wdth mt-5 text-2xl font-bold">{title}</h3>
                <p className="mt-2 text-sm leading-6 text-muted">{desc}</p>
              </article>
            ))}
          </div>
        </section>

        {/* CHAPTER 4: CTA */}
        <section className="border-t-2 border-ink bg-ink px-5 py-20 text-chart sm:px-8 sm:py-24">
          <div className="mx-auto flex max-w-[1440px] flex-col items-start justify-between gap-8 lg:flex-row lg:items-end">
            <div>
              <p className="text-xs font-bold uppercase tracking-[0.2em] text-chart/70">
                Try it live · Zero setup required
              </p>
              <h2 className="display-wdth mt-3 max-w-3xl text-4xl font-bold leading-[0.96] sm:text-6xl">
                Break a sensor in your browser.
                <br />
                Watch the neural net catch it.
              </h2>
            </div>
            <div className="flex flex-wrap gap-4">
              <Link
                href="/lab"
                className="inline-flex min-h-12 items-center rounded-[8px] border-2 border-chart bg-warm-front px-7 text-base font-bold text-white shadow-[4px_4px_0_0_#f6f5f0] transition-transform hover:-translate-x-0.5 hover:-translate-y-0.5 active:translate-x-1 active:translate-y-1 active:shadow-none"
              >
                Open 3D Fault Lab
              </Link>
              <Link
                href="/replay"
                className="inline-flex min-h-12 items-center rounded-[8px] border-2 border-chart bg-chart px-7 text-base font-bold text-ink"
              >
                Replay History
              </Link>
            </div>
          </div>
        </section>
      </main>

      <footer className="border-t-2 border-ink bg-surface px-5 py-6 text-center text-xs font-semibold text-muted">
        SkyGuard · SIH 2026 Problem Statement 26073 (MoES / IMD) · Zero gradients · Raw observations
        remain immutable
      </footer>
    </div>
  );
}
