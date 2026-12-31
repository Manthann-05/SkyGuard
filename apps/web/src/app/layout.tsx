import type { Metadata } from "next";
import { Archivo, IBM_Plex_Sans } from "next/font/google";
import type { ReactNode } from "react";
import "./globals.css";

const archivo = Archivo({
  subsets: ["latin"],
  axes: ["wdth"],
  variable: "--font-archivo",
  display: "swap",
});

const ibmPlexSans = IBM_Plex_Sans({
  subsets: ["latin"],
  weight: ["400", "500", "600", "700"],
  variable: "--font-ibm-plex-sans",
  display: "swap",
});

export const metadata: Metadata = {
  title: "SkyGuard — Trust Layer for Automatic Weather Stations",
  description:
    "AI/ML real-time anomaly detection across Temperature, Atmospheric Pressure, and Relative Humidity (SIH 2026 PS 26073 · MoES / IMD).",
};

export default function RootLayout({ children }: { children: ReactNode }) {
  const demoMode = process.env.NEXT_PUBLIC_DEMO_MODE === "true";

  return (
    <html lang="en" className={`${archivo.variable} ${ibmPlexSans.variable}`}>
      <body className="min-h-screen antialiased">
        {demoMode ? (
          <aside
            role="status"
            className="border-b-2 border-occluded bg-chart px-5 py-3 text-center text-xs text-ink"
          >
            <span className="mr-2 inline-flex border border-occluded px-1.5 py-0.5 font-bold uppercase text-occluded">
              Simulated
            </span>
            This demo includes simulated observations. They are labeled in each record and are not
            measured station data.
          </aside>
        ) : null}
        {children}
      </body>
    </html>
  );
}
