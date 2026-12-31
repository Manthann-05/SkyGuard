import type { Metadata } from "next";
import { Archivo, IBM_Plex_Mono, IBM_Plex_Sans } from "next/font/google";
import type { ReactNode } from "react";
import { ThemeProvider } from "@/components/ui/ThemeControl";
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

const ibmPlexMono = IBM_Plex_Mono({
  subsets: ["latin"],
  weight: ["400", "500", "600", "700"],
  variable: "--font-ibm-plex-mono",
  display: "swap",
});

export const metadata: Metadata = {
  title: "SkyGuard — 3D Trust Layer for Automatic Weather Stations",
  description:
    "AI/ML real-time anomaly detection across Temperature (°C), Atmospheric Pressure (hPa), and Relative Humidity (%) for MoES / IMD (SIH 2026 PS 26073).",
  icons: { icon: "/skyguard-mark.png" },
};

export default function RootLayout({ children }: { children: ReactNode }) {
  const demoMode = process.env.NEXT_PUBLIC_DEMO_MODE === "true";

  return (
    <html
      lang="en"
      data-theme="day"
      className={`${archivo.variable} ${ibmPlexSans.variable} ${ibmPlexMono.variable}`}
      suppressHydrationWarning
    >
      <body className="min-h-screen antialiased">
        <ThemeProvider>
          {demoMode ? (
            <aside
              role="status"
              className="border-b-2 border-occluded bg-surface px-5 py-2.5 text-center text-xs font-medium text-ink"
            >
              <span className="mr-2 inline-flex rounded-[4px] border-2 border-occluded px-1.5 py-0.5 font-bold uppercase text-occluded">
                Simulated
              </span>
              This demo includes simulated observations labeled in each record — not measured IMD
              station data.
            </aside>
          ) : null}
          {children}
        </ThemeProvider>
      </body>
    </html>
  );
}
