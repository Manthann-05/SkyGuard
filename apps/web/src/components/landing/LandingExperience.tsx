"use client";

import Link from "next/link";
import { StationGlobe } from "@/components/landing/StationGlobe";
import { useApiResource } from "@/lib/useApiResource";
import type { Station } from "@/lib/api";

const CASCADE = [
  ["L0", "Ingest", "Shape, order, duplicates"],
  ["L1", "Physics", "Range and physical rules"],
  ["L2", "Temporal", "Station-specific history"],
  ["L3", "Multivariate", "Relationships between channels"],
  ["L4", "Spatial", "Residuals across neighbours"],
  ["L5", "Verdict", "Evidence and calibrated confidence"],
] as const;

export function LandingExperience() {
  const stations = useApiResource<Station[]>("/stations?limit=500");
  const stationData = stations.status === "success" ? stations.data : [];
  const globeLabel =
    stations.status === "loading"
      ? "Loading stations from the API…"
      : stations.status === "error"
        ? "Station API unavailable. The schematic view has no station markers."
        : `${stations.data.length} station coordinates from the API · schematic, not a geographic map`;

  return (
    <main className="overflow-clip">
      <nav
        aria-label="Main navigation"
        className="mx-auto flex max-w-[1440px] flex-wrap items-center justify-between gap-4 px-5 py-5 sm:px-8"
      >
        <Link href="/" className="text-sm font-bold uppercase tracking-[0.16em]">
          SkyGuard <span className="text-isobar">/ Field notes</span>
        </Link>
        <div className="flex flex-wrap gap-x-5 gap-y-2 text-sm font-semibold">
          <Link className="min-h-11 content-center underline underline-offset-4" href="/console">
            Console
          </Link>
          <Link className="min-h-11 content-center underline underline-offset-4" href="/lab">
            Fault Lab
          </Link>
          <Link className="min-h-11 content-center underline underline-offset-4" href="/replay">
            Replay
          </Link>
        </div>
      </nav>

      <section
        aria-labelledby="landing-title"
        className="relative mx-auto grid min-h-[min(850px,calc(100svh-72px))] max-w-[1440px] items-center gap-8 px-5 pb-16 pt-8 sm:px-8 lg:grid-cols-[1.05fr_0.95fr]"
      >
        <div className="parallax-layer-front relative z-10 max-w-3xl">
          <p className="mb-5 text-xs font-bold uppercase tracking-[0.2em] text-isobar">
            SIH 2026 · PS 26073 · MoES / IMD
          </p>
          <h1
            id="landing-title"
            className="kinetic-heading display-wdth max-w-3xl text-5xl font-bold leading-[0.94] tracking-tight sm:text-7xl xl:text-8xl"
          >
            Weather is real.
            <br />
            Sensors can be wrong.
          </h1>
          <p className="mt-6 max-w-xl text-base leading-7 text-ink/80 sm:text-lg">
            SkyGuard puts each station reading in context: its physics, its own history, and the
            neighbours that saw the same sky.
          </p>
          <div className="mt-8 flex flex-wrap gap-4">
            <Link
              href="/console"
              className="sg-btn-shadow inline-flex min-h-11 items-center justify-center rounded-[6px] border-2 border-ink bg-isobar px-5 py-2.5 text-sm font-semibold text-white focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-isobar"
            >
              Open network console
            </Link>
            <Link
              href="/replay"
              className="inline-flex min-h-11 items-center justify-center rounded-[6px] border-2 border-ink bg-chart px-5 py-2.5 text-sm font-semibold text-ink focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-isobar"
            >
              Replay station evidence
            </Link>
          </div>
          <p className="mt-8 max-w-lg border-l-2 border-occluded pl-4 text-sm leading-6 text-ink/75">
            Measured inputs: temperature (°C), station pressure (hPa), and relative humidity (%).
            Location and time provide context.
          </p>
        </div>

        <div className="parallax-layer-back relative">
          <div className="isobar-orbit pointer-events-none absolute -inset-4" aria-hidden="true">
            <svg viewBox="0 0 640 560" className="h-full w-full" fill="none">
              <path d="M22 284C84 112 171 62 301 94c112 27 125 142 246 100 25-9 49-24 71-45" />
              <path d="M5 323c81-177 171-223 305-188 112 29 128 132 238 92 31-11 53-27 79-47" />
              <path d="M0 362c82-167 184-206 311-166 104 33 132 113 228 79 35-12 64-29 88-47" />
              <path d="M37 406c77-131 175-172 286-137 89 28 116 96 205 66 40-14 68-31 94-48" />
            </svg>
          </div>
          <div className="relative z-10">
            <StationGlobe
              stations={stationData}
              label={
                stations.status === "success"
                  ? globeLabel
                  : stations.status === "error"
                    ? globeLabel
                    : "Station markers appear when the API responds."
              }
            />
          </div>
          {stations.status === "error" ? (
            <p role="status" className="mt-2 text-center text-xs text-ink/70">
              {stations.message}
            </p>
          ) : null}
        </div>

        <p className="absolute bottom-3 left-5 text-[10px] font-semibold uppercase tracking-[0.16em] text-ink/55 sm:left-8">
          Scroll to follow one observation through the trust layer
        </p>
      </section>

      <section className="border-y-2 border-ink bg-ink px-5 py-14 text-chart sm:px-8 sm:py-20">
        <div className="mx-auto grid max-w-[1280px] gap-8 lg:grid-cols-[0.75fr_1.25fr]">
          <div className="parallax-layer-front">
            <p className="text-xs font-bold uppercase tracking-[0.18em] text-chart/70">
              The reading is only the beginning
            </p>
            <h2 className="display-wdth mt-4 max-w-xl text-4xl font-bold leading-tight sm:text-6xl">
              Six layers.
              <br />
              One accountable verdict.
            </h2>
            <p className="mt-5 max-w-md text-sm leading-6 text-chart/80">
              Cheap physical checks run first. Temporal, multivariate, and spatial evidence then
              helps separate a local sensor fault from a coherent weather event.
            </p>
          </div>
          <ol className="divide-y divide-chart/30 border-y border-chart/40">
            {CASCADE.map(([layer, title, description]) => (
              <li
                key={layer}
                className="parallax-layer-back grid gap-2 py-4 sm:grid-cols-[70px_170px_1fr] sm:items-baseline"
              >
                <span className="font-mono text-sm font-bold text-chart/65">{layer}</span>
                <h3 className="text-lg font-semibold">{title}</h3>
                <p className="text-sm text-chart/75">{description}</p>
              </li>
            ))}
          </ol>
        </div>
      </section>

      <section className="mx-auto grid max-w-[1280px] gap-8 px-5 py-16 sm:px-8 sm:py-24 lg:grid-cols-2">
        <div className="parallax-layer-front border-l-4 border-warm-front pl-5">
          <p className="text-xs font-bold uppercase tracking-[0.16em] text-warm-front">
            Evidence, not replacement
          </p>
          <h2 className="display-wdth mt-3 text-4xl font-bold sm:text-5xl">
            Raw observations stay immutable.
          </h2>
          <p className="mt-4 max-w-xl text-sm leading-6 text-ink/80">
            A suspicious value remains in the record. Any imputation is kept beside it, with its own
            method and uncertainty, for a person to review.
          </p>
        </div>
        <div className="parallax-layer-back flex flex-col justify-center border-t-2 border-ink pt-6 lg:border-l-2 lg:border-t-0 lg:pl-8 lg:pt-0">
          <p className="text-xs font-bold uppercase tracking-[0.16em] text-isobar">
            Replay the station record
          </p>
          <p className="mt-3 text-lg font-semibold">
            Step through API observations, timestamps, verdicts, and reported simulation status.
          </p>
          <div className="mt-6 flex flex-wrap gap-4">
            <Link
              href="/replay"
              className="min-h-11 content-center font-semibold text-isobar underline underline-offset-4"
            >
              Open observation replay
            </Link>
            <Link
              href="/lab"
              className="min-h-11 content-center font-semibold text-isobar underline underline-offset-4"
            >
              Try the simulated Fault Lab
            </Link>
          </div>
        </div>
      </section>

      <footer className="border-t border-ink/40 px-5 py-6 text-center text-xs text-ink/70">
        SkyGuard · Schematic globe markers use station API coordinates · No gradients
      </footer>
    </main>
  );
}
