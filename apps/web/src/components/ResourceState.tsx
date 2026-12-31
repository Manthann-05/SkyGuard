"use client";

export function LoadingState({ label }: { label: string }) {
  return (
    <div
      className="sg-card-3d-sm bg-surface-muted p-6 text-sm font-semibold text-muted"
      role="status"
    >
      Loading {label}…
    </div>
  );
}

export function ErrorState({ message, onRetry }: { message: string; onRetry: () => void }) {
  return (
    <div className="sg-card-3d-sm border-warm-front bg-surface p-6" role="alert">
      <p className="text-base font-bold">Could not load this view</p>
      <p className="mt-1 text-sm text-muted">{message}</p>
      <button
        type="button"
        onClick={onRetry}
        className="sg-btn-shadow mt-4 min-h-11 rounded-[6px] border-2 border-ink bg-isobar px-4 text-sm font-bold text-white focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-isobar"
      >
        Retry
      </button>
    </div>
  );
}
