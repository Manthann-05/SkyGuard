"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { DEMO_ALERTS } from "@/lib/demoData";

interface LiveVerdictEvent {
  station_id: string;
  ts: string;
  class: string;
  severity_level: string;
  confidence: number;
  explanation: string;
  simulated: boolean;
}

type ConnState = "connecting" | "connected" | "demo";

const WS_URL = process.env.NEXT_PUBLIC_WS_URL ?? "ws://localhost:8000/api/v1/live";
const MAX_BACKOFF_MS = 12000;

function toVerdictEvent(idx: number): LiveVerdictEvent {
  const alert = DEMO_ALERTS[idx % DEMO_ALERTS.length]!;
  return {
    station_id: alert.verdict.station_id,
    ts: alert.verdict.ts,
    class: alert.verdict.class,
    severity_level: alert.verdict.severity_level,
    confidence: alert.verdict.confidence,
    explanation: alert.verdict.explanation,
    simulated: true,
  };
}

export function LiveFeedStrip() {
  const [connState, setConnState] = useState<ConnState>("connecting");
  const [lastEvent, setLastEvent] = useState<LiveVerdictEvent>(() => toVerdictEvent(0));
  const [lastReceivedAt, setLastReceivedAt] = useState<string>("—");
  const [manualTick, setManualTick] = useState(0);
  const demoIndexRef = useRef(0);
  const reconnectTimer = useRef<number | null>(null);

  const handleReconnect = useCallback(() => {
    setManualTick((value) => value + 1);
  }, []);

  useEffect(() => {
    setLastReceivedAt(new Date().toLocaleTimeString("en-IN", { timeZone: "Asia/Kolkata" }));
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
          setConnState("connected");
        };
        socket.onmessage = (evt: MessageEvent<string>) => {
          if (closed) return;
          try {
            const parsed = JSON.parse(evt.data) as LiveVerdictEvent;
            setLastEvent(parsed);
            setLastReceivedAt(new Date().toLocaleTimeString("en-IN", { timeZone: "Asia/Kolkata" }));
          } catch {
            // Ignore malformed heartbeat frames.
          }
        };
        socket.onerror = () => {
          socket?.close();
        };
        socket.onclose = () => {
          if (closed) return;
          setConnState("demo");
          retries += 1;
          const delay = Math.min(MAX_BACKOFF_MS, 2000 * 2 ** Math.min(retries - 1, 3));
          reconnectTimer.current = window.setTimeout(connect, delay);
        };
      } catch {
        setConnState("demo");
      }
    }

    connect();

    return () => {
      closed = true;
      clearTimer();
      socket?.close();
    };
  }, [manualTick]);

  // Cycle simulated verdict frames cleanly when the live WebSocket is unavailable
  useEffect(() => {
    if (connState !== "demo") return;
    const id = window.setInterval(() => {
      demoIndexRef.current = (demoIndexRef.current + 1) % DEMO_ALERTS.length;
      setLastEvent(toVerdictEvent(demoIndexRef.current));
      setLastReceivedAt(new Date().toLocaleTimeString("en-IN", { timeZone: "Asia/Kolkata" }));
    }, 5500);
    return () => window.clearInterval(id);
  }, [connState]);

  const badgeClass =
    connState === "connected"
      ? "bg-clear text-white"
      : connState === "connecting"
        ? "bg-isobar text-white"
        : "bg-occluded text-white";

  const statusLabel =
    connState === "connected"
      ? "Live WebSocket connected"
      : connState === "connecting"
        ? "Connecting to live stream"
        : "Simulated stream replay";

  return (
    <div
      className="sg-card-3d mt-5 p-5 sm:p-6"
      aria-live="polite"
      aria-label="Live verdict WebSocket status"
    >
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-2.5">
          <span
            className={`inline-flex min-h-8 items-center rounded-[5px] border-2 border-ink px-3 text-[11px] font-bold uppercase tracking-wider ${badgeClass}`}
          >
            {statusLabel}
          </span>
          {connState === "demo" ? (
            <button
              type="button"
              onClick={handleReconnect}
              className="inline-flex min-h-8 items-center rounded-[5px] border-2 border-ink bg-surface-muted px-3 text-[11px] font-bold uppercase tracking-wider text-ink hover:bg-chart focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-isobar"
            >
              Retry live WS
            </button>
          ) : null}
        </div>
        <span className="font-mono text-xs font-semibold tabular-nums text-muted">
          Last frame (IST): {lastReceivedAt}
        </span>
      </div>

      <p className="mt-4 text-sm leading-6 text-ink sm:text-base">
        <strong className="font-bold">{lastEvent.station_id}</strong>{" "}
        <span className="mx-1.5 text-muted">·</span>
        <span className="inline-flex items-center rounded border border-ink bg-surface-muted px-1.5 py-0.5 font-mono text-xs font-bold uppercase">
          {lastEvent.class.replaceAll("_", " ")}
        </span>{" "}
        <span className="font-semibold text-muted">
          ({lastEvent.severity_level}, {(lastEvent.confidence * 100).toFixed(0)}% conf)
        </span>
        {lastEvent.simulated ? (
          <span className="ml-2 inline-flex items-center rounded border border-occluded px-1.5 py-0.5 text-[10px] font-bold uppercase text-occluded">
            Simulated
          </span>
        ) : null}
      </p>
      <p className="mt-1.5 text-sm text-muted">{lastEvent.explanation}</p>
    </div>
  );
}
