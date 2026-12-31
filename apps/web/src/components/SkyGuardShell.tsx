"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import type { ReactNode } from "react";
import { useEffect, useState } from "react";

const NAV_ITEMS = [
  { href: "/console", label: "Console" },
  { href: "/health", label: "Health" },
  { href: "/lab", label: "Fault Lab" },
  { href: "/replay", label: "Replay" },
];

export function SkyGuardShell({ children }: { children: ReactNode }) {
  const pathname = usePathname();
  const [nightShift, setNightShift] = useState(false);

  useEffect(() => {
    let enabled = false;
    try {
      enabled = window.localStorage.getItem("skyguard-theme") === "night";
    } catch {
      enabled = false;
    }
    setNightShift(enabled);
    document.documentElement.dataset.theme = enabled ? "night" : "day";
  }, []);

  function toggleTheme() {
    const enabled = !nightShift;
    setNightShift(enabled);
    document.documentElement.dataset.theme = enabled ? "night" : "day";
    try {
      window.localStorage.setItem("skyguard-theme", enabled ? "night" : "day");
    } catch {
      // Ignore storage errors in restricted contexts.
    }
  }

  return (
    <div className="min-h-screen bg-chart text-ink">
      <a
        href="#main-content"
        className="sr-only z-50 rounded-[6px] border-2 border-ink bg-surface p-3 text-ink focus:not-sr-only focus:fixed focus:left-4 focus:top-4"
      >
        Skip to content
      </a>
      <header className="sticky top-0 z-40 border-b-2 border-ink bg-surface">
        <div className="mx-auto flex max-w-[1440px] flex-wrap items-center justify-between gap-4 px-5 py-3.5 sm:px-8">
          <Link
            href="/"
            className="flex items-center gap-3 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-isobar"
            aria-label="SkyGuard home"
          >
            <span className="sg-card-3d-sm flex size-10 items-center justify-center bg-isobar text-sm font-black tracking-tight text-white">
              SG
            </span>
            <span>
              <span className="display-wdth block text-xl font-bold leading-none">SkyGuard</span>
              <span className="mt-0.5 block text-[10px] font-bold uppercase tracking-[0.18em] text-muted">
                AWS Trust Layer
              </span>
            </span>
          </Link>

          <nav
            aria-label="Main navigation"
            className="order-3 flex w-full flex-wrap gap-1.5 sm:order-none sm:w-auto"
          >
            {NAV_ITEMS.map((item) => {
              const active =
                pathname === item.href ||
                (item.href === "/console" && pathname.startsWith("/stations/"));
              return (
                <Link
                  key={item.href}
                  href={item.href}
                  aria-current={active ? "page" : undefined}
                  className={[
                    "inline-flex min-h-11 items-center rounded-[6px] px-3.5 text-sm font-bold transition-colors",
                    "focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-isobar",
                    active
                      ? "border-2 border-ink bg-ink text-chart"
                      : "border-2 border-transparent text-ink hover:border-ink hover:bg-surface-muted",
                  ].join(" ")}
                >
                  {item.label}
                </Link>
              );
            })}
          </nav>

          <div className="flex items-center gap-2.5">
            <button
              type="button"
              onClick={toggleTheme}
              className="sg-btn-shadow inline-flex min-h-11 items-center rounded-[6px] border-2 border-ink bg-surface-muted px-3.5 text-xs font-bold uppercase tracking-wider text-ink focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-isobar"
              aria-pressed={nightShift}
            >
              {nightShift ? "Light shift" : "Night shift"}
            </button>
          </div>
        </div>
      </header>

      <main id="main-content" className="mx-auto max-w-[1440px] px-5 py-8 sm:px-8 sm:py-12">
        {children}
      </main>

      <footer className="mt-8 border-t-2 border-ink bg-surface-muted px-5 py-6 text-center text-xs font-medium text-muted">
        SkyGuard · SIH 2026 PS 26073 (MoES / IMD) · T (°C) · P (hPa) · RH (%) · Times displayed in
        IST
      </footer>
    </div>
  );
}
