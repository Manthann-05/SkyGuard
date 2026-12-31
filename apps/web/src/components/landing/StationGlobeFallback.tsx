import type { Station } from "@/lib/api";

export function StationGlobeFallback({ stations, label }: { stations: Station[]; label: string }) {
  return (
    <figure
      role="img"
      aria-label={`Schematic station globe. ${stations.length} station markers use API coordinates.`}
      className="relative grid min-h-[300px] place-items-center sm:min-h-[420px]"
    >
      <svg viewBox="0 0 320 320" className="h-full max-h-[460px] w-full" aria-hidden="true">
        <circle
          cx="160"
          cy="160"
          r="115"
          fill="var(--color-surface-muted)"
          stroke="var(--color-ink)"
          strokeWidth="2"
        />
        <ellipse
          cx="160"
          cy="160"
          rx="54"
          ry="115"
          fill="none"
          stroke="var(--color-isobar)"
          strokeWidth="1.5"
        />
        <ellipse
          cx="160"
          cy="160"
          rx="92"
          ry="115"
          fill="none"
          stroke="var(--color-isobar)"
          strokeWidth="1"
        />
        <ellipse
          cx="160"
          cy="160"
          rx="115"
          ry="45"
          fill="none"
          stroke="var(--color-isobar)"
          strokeWidth="1.5"
        />
        <ellipse
          cx="160"
          cy="160"
          rx="115"
          ry="82"
          fill="none"
          stroke="var(--color-isobar)"
          strokeWidth="1"
        />
        {stations.map((station) => {
          const latitude = (station.lat * Math.PI) / 180;
          const longitude = (station.lon * Math.PI) / 180;
          return (
            <circle
              key={station.id}
              cx={160 + Math.sin(longitude) * Math.cos(latitude) * 105}
              cy={160 - Math.sin(latitude) * 105}
              r="4"
              fill="var(--color-isobar)"
              stroke="var(--color-ink)"
              strokeWidth="1"
            >
              <title>{station.name}</title>
            </circle>
          );
        })}
      </svg>
      <figcaption className="absolute bottom-1 left-1/2 max-w-[90%] -translate-x-1/2 border border-ink bg-chart px-3 py-2 text-center text-xs text-ink">
        {label}
      </figcaption>
    </figure>
  );
}
