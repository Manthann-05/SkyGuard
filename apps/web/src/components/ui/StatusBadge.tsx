import type { DataSource } from "@/lib/useApiResource";

export function DataSourceBadge({ source, onRetry }: { source: DataSource; onRetry?: () => void }) {
  if (source === "live") {
    return (
      <span className="inline-flex min-h-8 items-center gap-2 rounded-[6px] border-2 border-ink bg-clear px-3 text-[11px] font-bold uppercase tracking-wider text-white">
        <span className="inline-block size-2 rounded-full bg-white" aria-hidden="true" />
        Live API connected
      </span>
    );
  }
  return (
    <div className="inline-flex flex-wrap items-center gap-2 rounded-[6px] border-2 border-ink bg-surface px-3 py-1 text-[11px] font-bold uppercase tracking-wider text-occluded">
      <span className="inline-block size-2 rounded-full bg-occluded" aria-hidden="true" />
      <span>Simulated demo data</span>
      {onRetry ? (
        <button
          type="button"
          onClick={onRetry}
          className="ml-1 underline decoration-2 underline-offset-2 text-ink hover:text-isobar focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-isobar"
        >
          Retry live
        </button>
      ) : null}
    </div>
  );
}

export function StatusBadge({
  kind,
  label,
}: {
  kind: "fault" | "weather" | "clear" | "info" | "warn";
  label: string;
}) {
  const classes: Record<typeof kind, string> = {
    fault: "border-ink bg-warm-front text-white",
    weather: "border-ink bg-occluded text-white",
    clear: "border-ink bg-clear text-white",
    info: "border-ink bg-surface-muted text-ink",
    warn: "border-ink bg-isobar text-white",
  };
  return (
    <span
      className={`inline-flex min-h-7 items-center rounded-[5px] border-2 px-2.5 text-[11px] font-bold uppercase tracking-wider ${classes[kind]}`}
    >
      {label}
    </span>
  );
}
