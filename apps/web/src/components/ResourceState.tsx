"use client";

export function LoadingState({ label }: { label: string }) {
  return (
    <p className="border border-ink/40 bg-chart p-5 text-sm text-ink/75" role="status">
      Loading {label}…
    </p>
  );
}

export function ErrorState({ message, onRetry }: { message: string; onRetry: () => void }) {
  return (
    <div className="border-2 border-warm-front bg-chart p-5" role="alert">
      <p className="font-semibold">Could not load this data</p>
      <p className="mt-1 text-sm">{message}</p>
      <button
        type="button"
        onClick={onRetry}
        className="mt-3 min-h-11 rounded-[6px] border-2 border-ink bg-chart px-4 text-sm font-semibold text-ink focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-isobar"
      >
        Try again
      </button>
    </div>
  );
}
