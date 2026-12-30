"use client";

import { useCallback, useEffect, useRef, useState } from "react";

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
const MAX_BACKOFF_MS = 8000;

export function LiveFeedStrip() {
  const [connState, setConnState] = useState<ConnState>("connecting");
  const [lastEvent, setLastEvent] = useState<LiveVerdictEvent | null>(null);
  const [lastReceivedAt, setLastReceivedAt] = useState<string | null>(null);
  const [attempt, setAttempt] = useState(0);
  const [manualTick, setManualTick] = useState(0);
  const reconnectTimer = useRef<number | null>(null);

  const handleReconnect = useCallback(() => {
    setAttempt(0);
    setManualTick((value) => value + 1);
  }, []);

  useEffect(() => {
    let closed = false;
    let socket: WebSocket | null = null;
    let retries = 0;

    function clearTimer() {
      if (reconnectTimer.current !== null) {
        window.clearTimeout(reconnectTimer.current);
        reconnectTimer.current = null;
      }
    }

    function connect() {
      if (closed) return;
      clearTimer();
      setConnState("connecting");

      try {
        socket = new WebSocket(WS_URL);
        socket.onopen = () => {
          if (closed) return;
          retries = 0;
          setAttempt(0);
          setConnState("connected");
        };
        socket.onmessage = (evt: MessageEvent<string>) => {
          if (closed) return;
          try {
            const parsed = JSON.parse(evt.data) as LiveVerdictEvent;
            setLastEvent(parsed);
            setLastReceivedAt(new Date().toLocaleTimeString("en-IN", { timeZone: "Asia/Kolkata" }));
          } catch {
            // Ignore malformed non-JSON heartbeat frames.
          }
        };
        socket.onerror = () => {
          socket?.close();
        };
        socket.onclose = () => {
          if (closed) return;
          setConnState("disconnected");
          retries += 1;
          setAttempt(retries);
          const delay = Math.min(MAX_BACKOFF_MS, 1000 * 2 ** Math.min(retries - 1, 3));
          reconnectTimer.current = window.setTimeout(connect, delay);
        };
      } catch {
        setConnState("disconnected");
      }
    }

    connect();

    return () => {
      closed = true;
      clearTimer();
      socket?.close();
    };
  }, [manualTick]);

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
        <div className="flex flex-wrap items-center gap-2">
          <span
            className={`inline-flex items-center rounded-[4px] border border-ink px-2.5 py-1 text-xs font-semibold uppercase tracking-wider ${badgeClass}`}
          >
            {statusLabel}
          </span>
          {connState === "disconnected" ? (
            <button
              type="button"
              onClick={handleReconnect}
              className="inline-flex min-h-8 items-center rounded-[4px] border border-ink bg-chart px-2.5 text-xs font-semibold text-ink hover:border-isobar focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-isobar"
            >
              Reconnect{attempt > 0 ? ` (retry ${attempt})` : ""}
            </button>
          ) : null}
        </div>
        {lastReceivedAt ? (
          <span className="tabular-nums text-xs text-ink/80">
            Last frame (IST): {lastReceivedAt}
          </span>
        ) : (
          <span className="text-xs text-ink/75">Waiting for live verdict frame…</span>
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
