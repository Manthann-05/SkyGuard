"use client";

import { useEffect, useState } from "react";

interface LiveVerdictEvent {
  station_id: string;
  ts: string;
  class: string;
  severity_level: string;
  confidence: number;
  explanation: string;
  simulated: boolean;
}

type ConnState = "connecting" | "connected" | "disconnected";

const WS_URL = process.env.NEXT_PUBLIC_WS_URL ?? "ws://localhost:8000/api/v1/live";

export function LiveFeedStrip() {
  const [connState, setConnState] = useState<ConnState>("connecting");
  const [lastEvent, setLastEvent] = useState<LiveVerdictEvent | null>(null);
  const [lastReceivedAt, setLastReceivedAt] = useState<string | null>(null);

  useEffect(() => {
    let closed = false;
    let socket: WebSocket | null = null;

    try {
      socket = new WebSocket(WS_URL);
      socket.onopen = () => {
        if (!closed) setConnState("connected");
      };
      socket.onmessage = (evt: MessageEvent<string>) => {
        if (closed) return;
        try {
          const parsed = JSON.parse(evt.data) as LiveVerdictEvent;
          setLastEvent(parsed);
          setLastReceivedAt(new Date().toLocaleTimeString("en-IN", { timeZone: "Asia/Kolkata" }));
        } catch {
          // Ignore malformed non-JSON heartbeat frames
        }
      };
      socket.onerror = () => {
        if (!closed) setConnState("disconnected");
      };
      socket.onclose = () => {
        if (!closed) setConnState("disconnected");
      };
    } catch {
      setConnState("disconnected");
    }

    return () => {
      closed = true;
      socket?.close();
    };
  }, []);

  const badgeClass =
    connState === "connected"
      ? "bg-clear text-white"
      : connState === "connecting"
        ? "bg-isobar text-white"
        : "bg-warm-front text-white";

  const statusLabel =
    connState === "connected"
      ? "Live socket connected"
      : connState === "connecting"
        ? "Connecting to stream"
        : "Stream offline";

  return (
    <div
      className="mt-6 rounded-[6px] border-2 border-ink bg-chart p-4"
      aria-live="polite"
      aria-label="Live verdict WebSocket status"
    >
      <div className="flex flex-wrap items-center justify-between gap-3">
        <span
          className={`inline-flex items-center rounded-[4px] border border-ink px-2.5 py-1 text-xs font-semibold uppercase tracking-wider ${badgeClass}`}
        >
          {statusLabel}
        </span>
        {lastReceivedAt ? (
          <span className="tabular-nums text-xs text-ink/80">
            Last frame (IST): {lastReceivedAt}
          </span>
        ) : (
          <span className="text-xs text-ink/75">Waiting for live verdict frame...</span>
        )}
      </div>
      {lastEvent ? (
        <p className="mt-3 text-sm text-ink">
          <strong className="font-semibold">{lastEvent.station_id}</strong> ·{" "}
          <span className="font-mono text-xs uppercase">{lastEvent.class}</span> (
          {lastEvent.severity_level}, conf {(lastEvent.confidence * 100).toFixed(0)}%)
          {lastEvent.simulated ? " · Simulated" : ""} — {lastEvent.explanation}
        </p>
      ) : null}
    </div>
  );
}
