"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import type { ReactNode } from "react";
import { useEffect, useState } from "react";

const NAV_ITEMS = [
  { href: "/console", label: "Console" },
  { href: "/health", label: "Sensor health" },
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
      // Ignore storage failures in restricted browsing contexts.
    }
  }

  return (
    <div className="min-h-screen">
      <a
        href="#main-content"
        className="sr-only z-50 rounded bg-chart p-3 text-ink focus:not-sr-only focus:fixed focus:left-4 focus:top-4"
      >
        Skip to content
      </a>
      <header className="border-b-2 border-ink bg-chart">
        <div className="mx-auto flex max-w-[1440px] flex-wrap items-center justify-between gap-4 px-5 py-4 sm:px-8">
          <Link href="/" className="flex items-center gap-3" aria-label="SkyGuard home">
            <span className="flex size-10 items-center justify-center border-2 border-ink bg-isobar text-sm font-bold text-white">
              SG
            </span>
            <span>
              <span className="block text-lg font-bold leading-tight">SkyGuard</span>
              <span className="block text-[10px] font-semibold uppercase tracking-[0.16em] text-ink/70">
                AWS trust console
              </span>
            </span>
          </Link>
          <nav
            aria-label="Main navigation"
            className="order-3 flex w-full gap-2 sm:order-none sm:w-auto"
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
                    "inline-flex min-h-11 items-center border-b-2 px-3 text-sm font-semibold",
                    "focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-isobar",
                    active
                      ? "border-isobar text-isobar"
                      : "border-transparent text-ink/75 hover:border-ink hover:text-ink",
                  ].join(" ")}
                >
                  {item.label}
                </Link>
              );
            })}
          </nav>
          <button
            type="button"
            onClick={toggleTheme}
            className="sg-btn-shadow inline-flex min-h-11 items-center rounded-[6px] border-2 border-ink bg-chart px-3 text-xs font-semibold text-ink focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-isobar"
            aria-pressed={nightShift}
          >
            {nightShift ? "Day shift" : "Night shift"}
          </button>
        </div>
      </header>
      <main id="main-content" className="mx-auto max-w-[1440px] px-5 py-8 sm:px-8 sm:py-10">
        {children}
      </main>
      <footer className="border-t border-ink/30 px-5 py-5 text-center text-xs text-ink/70">
        SkyGuard · T (°C) · P (hPa) · RH (%) · Times shown in IST
      </footer>
    </div>
  );
}
