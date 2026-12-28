import Link from "next/link";
import { LiveFeedStrip } from "@/components/LiveFeedStrip";
import { Button } from "@/components/ui/Button";

interface TokenSwatch {
  name: string;
  hex: string;
  role: string;
  bgClass: string;
  textClass: string;
}

const TOKENS: TokenSwatch[] = [
  {
    name: "chart",
    hex: "#E9EEF0",
    role: "Light page ground",
    bgClass: "bg-chart",
    textClass: "text-ink",
  },
  {
    name: "ink",
    hex: "#0E2233",
    role: "Ink, borders, night-shift",
    bgClass: "bg-ink",
    textClass: "text-white",
  },
  {
    name: "isobar",
    hex: "#1F5AA6",
    role: "Data lines, primary CTA",
    bgClass: "bg-isobar",
    textClass: "text-white",
  },
  {
    name: "warm-front",
    hex: "#C8372D",
    role: "Sensor fault",
    bgClass: "bg-warm-front",
    textClass: "text-white",
  },
  {
    name: "occluded",
    hex: "#6B3FA0",
    role: "Genuine weather event",
    bgClass: "bg-occluded",
    textClass: "text-white",
  },
  {
    name: "clear",
    hex: "#1E7F63",
    role: "Healthy station",
    bgClass: "bg-clear",
    textClass: "text-white",
  },
];

export default function HomePage() {
  return (
    <main className="mx-auto max-w-5xl px-6 py-16">
      <header className="border-b-2 border-ink pb-8">
        <p className="mb-3 text-xs font-semibold uppercase tracking-[0.18em] text-isobar">
          SIH 2026 PS 26073 · MoES / IMD
        </p>
        <h1 className="display-wdth text-5xl font-bold leading-[0.98] tracking-tight sm:text-7xl">
          SkyGuard
        </h1>
        <p className="mt-4 max-w-2xl text-base leading-relaxed text-ink/90">
          Trust layer for Automatic Weather Stations across Temperature (°C), Atmospheric Pressure
          (hPa), and Relative Humidity (%). Inspect live verdicts, station history, and reported
          sensor health in the operations console.
        </p>
        <Link href="/console" className="mt-6 inline-flex">
          <Button variant="primary">Open network console</Button>
        </Link>
      </header>

      <section className="mt-10" aria-labelledby="tokens-heading">
        <h2 id="tokens-heading" className="text-sm font-semibold uppercase tracking-[0.14em]">
          Synoptic Color Tokens (Zero Gradients)
        </h2>
        <div className="mt-4 grid grid-cols-2 gap-4 sm:grid-cols-3">
          {TOKENS.map((token) => (
            <div
              key={token.name}
              className={`rounded-[6px] border-2 border-ink p-4 ${token.bgClass} ${token.textClass}`}
            >
              <div className="font-mono text-xs font-semibold">{token.hex}</div>
              <div className="mt-2 text-lg font-bold">{token.name}</div>
              <div className="mt-1 text-xs opacity-90">{token.role}</div>
            </div>
          ))}
        </div>
      </section>

      <section className="mt-10" aria-labelledby="buttons-heading">
        <h2 id="buttons-heading" className="text-sm font-semibold uppercase tracking-[0.14em]">
          Tactile Button Primitives
        </h2>
        <div className="mt-4 flex flex-wrap gap-4">
          <Button variant="primary">Primary Isobar</Button>
          <Button variant="secondary">Secondary Chart</Button>
          <Button variant="fault">Fault Alert</Button>
          <Button variant="weather">Weather Event</Button>
          <Button variant="clear">Clear Status</Button>
        </div>
      </section>

      <section className="mt-10 border-t-2 border-ink pt-6" aria-labelledby="units-heading">
        <h2 id="units-heading" className="text-sm font-semibold uppercase tracking-[0.14em]">
          Live Verdict Feed (L0–L5)
        </h2>
        <p className="tabular-nums mt-2 text-sm text-ink/85">
          Reference input units: T (°C) · P (hPa) · RH (%). The stream displays finalized API
          verdicts and labels simulated readings.
        </p>
        <LiveFeedStrip />
      </section>
    </main>
  );
}
