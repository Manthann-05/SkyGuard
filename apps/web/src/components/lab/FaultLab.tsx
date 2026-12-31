"use client";

import dynamic from "next/dynamic";
import { useEffect, useState } from "react";

const SignalCore3D = dynamic(
  () => import("@/components/scenes/SignalCore3D").then((m) => m.SignalCore3D),
  {
    ssr: false,
    loading: () => (
      <div className="flex h-[250px] items-center justify-center rounded-[12px] bg-surface-muted text-sm font-semibold text-muted">
        Loading 3D L3 signal core…
      </div>
    ),
  },
);

type RuntimeModule = typeof import("onnxruntime-web");
type RuntimeSession = import("onnxruntime-web").InferenceSession;
type Triple = [number, number, number];
type ModelMetadata = {
  version: string;
  means: Triple;
  stds: Triple;
  err_threshold: number;
  channel_thresholds: Triple;
  data_mode: "simulated";
  input_shape: [24, 3];
  channel_order: ["t_c", "p_hpa", "rh_pct"];
};
type InputMetadata = Pick<ModelMetadata, "means" | "stds">;
type ScenarioId =
  "normal" | "temperature-spike" | "pressure-step" | "humidity-frozen" | "temperature-bias";
type Scenario = { id: ScenarioId; label: string; description: string; defaultScale: number };
type ChannelResult = {
  label: string;
  unit: string;
  latestInput: number;
  latestReconstruction: number;
  error: number;
  threshold: number;
  exceeded: boolean;
};
type InferenceResult = {
  totalError: number;
  totalThreshold: number;
  inferenceMs: number;
  channels: ChannelResult[];
};
type LoadState = { status: "loading" } | { status: "ready" } | { status: "error"; message: string };

const SCENARIOS: Scenario[] = [
  {
    id: "normal",
    label: "Normal cycle",
    description: "Clean diurnal T, P (12 h tide), and RH variation across 24 hours.",
    defaultScale: 1,
  },
  {
    id: "temperature-spike",
    label: "Temp spike",
    description: "Injects a sharp single-hour temperature spike at hour 24.",
    defaultScale: 1.0,
  },
  {
    id: "pressure-step",
    label: "Pressure step",
    description: "Adds an abrupt barometric offset across the latest 6 readings.",
    defaultScale: 1.0,
  },
  {
    id: "humidity-frozen",
    label: "Frozen RH",
    description: "Pins the final 12 relative humidity readings to a stuck value.",
    defaultScale: 1.0,
  },
  {
    id: "temperature-bias",
    label: "Temp step bias",
    description: "Adds a Mungeshpur-style warm offset across the last 8 hours.",
    defaultScale: 1.0,
  },
];

const CHANNELS = [
  { label: "Temperature", unit: "°C" },
  { label: "Station pressure", unit: "hPa" },
  { label: "Relative humidity", unit: "%" },
] as const;

const SIMULATED_PREVIEW_METADATA: InputMetadata = {
  means: [24.217, 954.364, 60.516],
  stds: [9.356, 87.658, 21.255],
};

function triple(value: unknown, name: string): Triple {
  if (
    !Array.isArray(value) ||
    value.length !== 3 ||
    value.some((entry) => typeof entry !== "number" || !Number.isFinite(entry))
  ) {
    throw new Error(`Invalid ${name} metadata.`);
  }
  return [value[0] as number, value[1] as number, value[2] as number];
}

function readModelMetadata(value: unknown): ModelMetadata {
  if (typeof value !== "object" || value === null) {
    throw new Error("Model metadata is not an object.");
  }
  const r = value as Record<string, unknown>;
  const means = triple(r.means, "means");
  const stds = triple(r.stds, "stds");
  const channelThresholds = triple(r.channel_thresholds, "channel_thresholds");
  if (
    typeof r.version !== "string" ||
    typeof r.err_threshold !== "number" ||
    !Number.isFinite(r.err_threshold)
  ) {
    throw new Error("Unsupported L3 model contract.");
  }
  return {
    version: r.version,
    means,
    stds,
    err_threshold: r.err_threshold,
    channel_thresholds: channelThresholds,
    data_mode: "simulated",
    input_shape: [24, 3],
    channel_order: ["t_c", "p_hpa", "rh_pct"],
  };
}

function scenarioWindow(
  metadata: InputMetadata,
  scenario: ScenarioId,
  scale: number,
): Float32Array {
  const rows: Triple[] = Array.from({ length: 24 }, (_, hour) => {
    const daily = (2 * Math.PI * (hour - 8)) / 24;
    const tide = (2 * Math.PI * hour) / 12;
    return [
      metadata.means[0] + metadata.stds[0] * 0.25 * Math.sin(daily),
      metadata.means[1] + metadata.stds[1] * 0.025 * Math.sin(tide),
      metadata.means[2] + metadata.stds[2] * 0.2 * Math.cos(daily),
    ];
  });

  if (scenario === "temperature-spike") {
    const last = rows[23];
    if (last) last[0] += 12 * scale;
  } else if (scenario === "pressure-step") {
    for (const row of rows.slice(18)) row[1] += 20 * scale;
  } else if (scenario === "humidity-frozen") {
    const pinned = rows[11];
    if (pinned) for (const row of rows.slice(12)) row[2] = pinned[2];
  } else if (scenario === "temperature-bias") {
    for (const row of rows.slice(16)) row[0] += 3.5 * scale;
  }

  return new Float32Array(rows.flat());
}

function scoreReconstruction(
  input: Float32Array,
  reconstruction: Float32Array,
  metadata: ModelMetadata,
  inferenceMs: number,
): InferenceResult {
  const channels = CHANNELS.map((channel, cIdx) => {
    const mean = metadata.means[cIdx] ?? 0;
    const std = metadata.stds[cIdx] ?? 1;
    const threshold = metadata.channel_thresholds[cIdx] ?? 1;
    let fullSq = 0;
    let tailSq = 0;
    for (let h = 0; h < 24; h += 1) {
      const off = h * 3 + cIdx;
      const diff = ((input[off] ?? 0) - mean) / std - (reconstruction[off] ?? 0);
      const sq = diff * diff;
      fullSq += sq;
      if (h >= 18) tailSq += sq;
    }
    const err = 0.4 * (fullSq / 24) + 0.6 * (tailSq / 6);
    return {
      label: channel.label,
      unit: channel.unit,
      latestInput: input[23 * 3 + cIdx] ?? 0,
      latestReconstruction: (reconstruction[23 * 3 + cIdx] ?? 0) * std + mean,
      error: err,
      threshold,
      exceeded: err > threshold,
    };
  });
  const totalError = channels.reduce((sum, c) => sum + c.error, 0) / channels.length;
  return { totalError, totalThreshold: metadata.err_threshold, inferenceMs, channels };
}

export function FaultLab() {
  const [loadState, setLoadState] = useState<LoadState>({ status: "loading" });
  const [runtime, setRuntime] = useState<RuntimeModule | null>(null);
  const [session, setSession] = useState<RuntimeSession | null>(null);
  const [metadata, setMetadata] = useState<ModelMetadata | null>(null);
  const [scenarioId, setScenarioId] = useState<ScenarioId>("temperature-spike");
  const [scale, setScale] = useState<number>(1.0);
  const [result, setResult] = useState<InferenceResult | null>(null);
  const [inferenceError, setInferenceError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    let activeSession: RuntimeSession | null = null;

    async function load() {
      try {
        const [rt, metaResp] = await Promise.all([
          import("onnxruntime-web"),
          fetch("/models/l3_autoencoder.metadata.json"),
        ]);
        if (!metaResp.ok) throw new Error(`Metadata HTTP ${metaResp.status}`);
        const meta = readModelMetadata(await metaResp.json());
        rt.env.wasm.numThreads = 1;
        rt.env.wasm.wasmPaths = {
          mjs: new URL("/onnxruntime/ort-wasm-simd-threaded.mjs", window.location.origin).href,
          wasm: new URL("/onnxruntime/ort-wasm-simd-threaded.wasm", window.location.origin).href,
        };
        const sess = await rt.InferenceSession.create("/models/l3_autoencoder.onnx", {
          executionProviders: ["wasm"],
          graphOptimizationLevel: "all",
        });
        if (cancelled) {
          await sess.release();
          return;
        }
        activeSession = sess;
        setRuntime(rt);
        setSession(sess);
        setMetadata(meta);
        setLoadState({ status: "ready" });
      } catch (err) {
        if (!cancelled) {
          setLoadState({
            status: "error",
            message: err instanceof Error ? err.message : "ONNX runtime unavailable.",
          });
        }
      }
    }

    void load();
    return () => {
      cancelled = true;
      if (activeSession) void activeSession.release();
    };
  }, []);

  useEffect(() => {
    if (!runtime || !session || !metadata) return;
    const rt = runtime;
    const sess = session;
    const meta = metadata;
    let cancelled = false;
    const input = scenarioWindow(meta, scenarioId, scale);
    setInferenceError(null);

    async function run() {
      try {
        const t0 = performance.now();
        const tensor = new rt.Tensor("float32", input, [1, 24, 3]);
        const outputs = await sess.run({ raw_window: tensor });
        const ms = performance.now() - t0;
        const out = outputs.reconstruction;
        if (!out || !(out.data instanceof Float32Array)) {
          throw new Error("Invalid ONNX output tensor.");
        }
        if (!cancelled) setResult(scoreReconstruction(input, out.data, meta, ms));
      } catch (err) {
        if (!cancelled) {
          setInferenceError(err instanceof Error ? err.message : "Inference failed.");
        }
      }
    }

    void run();
    return () => {
      cancelled = true;
    };
  }, [metadata, runtime, scenarioId, scale, session]);

  const selected = SCENARIOS.find((s) => s.id === scenarioId);
  const ratio = result ? result.totalError / result.totalThreshold : 0;
  const coreStatus = result
    ? ratio > 1
      ? "ANOMALY DETECTED"
      : "WITHIN THRESHOLD"
    : loadState.status === "error"
      ? "MODEL UNAVAILABLE"
      : "AWAITING RESULT";
  const previewWindow = scenarioWindow(SIMULATED_PREVIEW_METADATA, scenarioId, scale);
  const previewOffset = 23 * 3;
  const previewReadings = CHANNELS.map((channel, index) => ({
    ...channel,
    value: previewWindow[previewOffset + index] ?? 0,
  }));

  return (
    <div className="space-y-10">
      <header className="grid gap-6 border-b-2 border-ink pb-8 lg:grid-cols-[1.2fr_0.8fr] lg:items-center">
        <div>
          <span className="inline-flex min-h-8 items-center rounded-[6px] border-2 border-ink bg-surface px-3 text-[11px] font-bold uppercase tracking-[0.16em] text-occluded">
            {loadState.status === "error"
              ? "Simulated Input Preview · Model Unavailable"
              : "In-Browser ONNX Runtime · Simulated Inputs"}
          </span>
          <h1 className="display-wdth mt-4 text-5xl font-bold leading-[0.94] sm:text-7xl">
            Fault Lab
          </h1>
          <p className="mt-4 max-w-2xl text-base leading-7 text-muted">
            Inject synthetic sensor faults into a 24-hour T/P/RH window and watch the real{" "}
            <strong className="text-ink">359-parameter L3 Conv1D Autoencoder</strong> run locally in
            your browser via WebAssembly.
          </p>
        </div>
        <div className="sg-stage-frame p-3">
          <SignalCore3D ratio={ratio} heightClass="h-[220px] sm:h-[250px]" />
          <div className="mt-2 flex items-center justify-between px-1 text-xs font-bold text-muted">
            <span>3D L3 Signal Core</span>
            <span
              className={result ? (ratio > 1 ? "text-warm-front" : "text-clear") : "text-muted"}
            >
              {coreStatus}
            </span>
          </div>
        </div>
      </header>

      {/* Fault Controls */}
      <section className="grid gap-6 lg:grid-cols-[1.15fr_0.85fr]">
        <div className="sg-card-3d p-6">
          <p className="text-xs font-bold uppercase tracking-[0.18em] text-isobar">01 / Inject</p>
          <h2 className="display-wdth mt-1 text-2xl font-bold">Choose fault scenario</h2>
          <div className="mt-4 flex flex-wrap gap-2.5">
            {SCENARIOS.map((s) => (
              <button
                key={s.id}
                type="button"
                onClick={() => setScenarioId(s.id)}
                aria-pressed={s.id === scenarioId}
                className={`sg-btn-shadow min-h-11 rounded-[6px] border-2 border-ink px-4 text-sm font-bold ${
                  s.id === scenarioId
                    ? "bg-isobar text-white"
                    : "bg-surface text-ink hover:bg-surface-muted"
                }`}
              >
                {s.label}
              </button>
            ))}
          </div>
          <p className="mt-4 text-sm leading-6 text-muted">{selected?.description}</p>

          {scenarioId !== "normal" && scenarioId !== "humidity-frozen" ? (
            <div className="mt-5 rounded-[8px] border-2 border-ink bg-surface-muted p-4">
              <div className="flex justify-between text-xs font-bold uppercase tracking-wider">
                <label htmlFor="fault-scale">Fault magnitude multiplier</label>
                <span className="font-mono tabular-nums">{scale.toFixed(1)}×</span>
              </div>
              <input
                id="fault-scale"
                type="range"
                min={0.5}
                max={2.5}
                step={0.1}
                value={scale}
                onChange={(e) => setScale(Number(e.target.value))}
                className="mt-3 min-h-9 w-full accent-warm-front"
              />
            </div>
          ) : null}
        </div>

        {/* Combined Verdict Readout */}
        <aside className="sg-card-3d flex flex-col justify-between bg-ink p-6 text-chart">
          <div>
            <p className="text-[11px] font-bold uppercase tracking-[0.18em] text-chart/70">
              Combined L3 Reconstruction Score
            </p>
            <p className="display-wdth tabular-nums mt-3 text-6xl font-bold">
              {result ? result.totalError.toFixed(3) : "—"}
            </p>
            <p className="mt-1 font-mono text-xs text-chart/75">
              Threshold: {result ? result.totalThreshold.toFixed(3) : "—"} · Runtime:{" "}
              {result ? `${result.inferenceMs.toFixed(1)} ms` : "loading…"}
            </p>
          </div>
          <div className="mt-6 border-t border-chart/25 pt-4">
            <p className="text-sm font-bold">
              {result
                ? result.totalError > result.totalThreshold
                  ? "Error exceeds L3 threshold — multivariate relationship broken."
                  : "Reconstruction matches learned diurnal/tide signature."
                : loadState.status === "error"
                  ? loadState.message
                  : "Initializing WebAssembly ONNX session…"}
            </p>
            <p className="mt-2 text-xs text-chart/65">
              {metadata ? `Model: ${metadata.version} · Local WASM` : "Preparing model metadata"}
            </p>
          </div>
        </aside>
      </section>

      {loadState.status === "error" ? (
        <section
          aria-labelledby="simulated-preview-heading"
          className="sg-card-3d border-2 border-occluded p-5"
          role="status"
        >
          <h2 id="simulated-preview-heading" className="display-wdth text-xl font-bold">
            Simulated scenario input
          </h2>
          <p className="mt-1 text-sm leading-6 text-muted">
            The ONNX model could not load. These generated readings are for preview only; no
            inference, anomaly score, or verdict is available.
          </p>
          <dl className="mt-4 grid gap-3 sm:grid-cols-3">
            {previewReadings.map((reading) => (
              <div
                key={reading.label}
                className="rounded-[8px] border-2 border-ink bg-surface-muted p-3"
              >
                <dt className="text-xs font-bold uppercase tracking-wider text-muted">
                  {reading.label}
                </dt>
                <dd className="mt-1 font-mono text-lg font-bold tabular-nums">
                  {reading.value.toFixed(1)} {reading.unit}
                </dd>
              </div>
            ))}
          </dl>
        </section>
      ) : null}

      {inferenceError ? (
        <div role="alert" className="sg-card-3d-sm border-warm-front p-4 text-sm font-semibold">
          {inferenceError}
        </div>
      ) : null}

      {/* Channel Reconstruction Breakdown */}
      {result ? (
        <section className="grid gap-4 md:grid-cols-3">
          {result.channels.map((ch) => {
            const pct = Math.min(100, (ch.error / Math.max(ch.threshold * 1.6, 0.001)) * 100);
            return (
              <article key={ch.label} className="sg-card-3d p-5">
                <div className="flex items-center justify-between gap-2">
                  <h3 className="display-wdth text-xl font-bold">{ch.label}</h3>
                  <span
                    className={`rounded border-2 border-ink px-2 py-0.5 text-[10px] font-bold uppercase text-white ${
                      ch.exceeded ? "bg-warm-front" : "bg-clear"
                    }`}
                  >
                    {ch.exceeded ? "Fault" : "OK"}
                  </span>
                </div>
                <p className="mt-2 font-mono text-xs tabular-nums text-muted">
                  Raw {ch.latestInput.toFixed(1)} {ch.unit} · Recon{" "}
                  {ch.latestReconstruction.toFixed(1)} {ch.unit}
                </p>
                <div className="mt-4 h-4 w-full overflow-hidden rounded-[4px] border-2 border-ink bg-surface-muted">
                  <div
                    className={`h-full transition-all duration-200 ${
                      ch.exceeded ? "bg-warm-front" : "bg-isobar"
                    }`}
                    style={{ width: `${pct}%` }}
                  />
                </div>
                <p className="mt-2 font-mono text-xs font-bold tabular-nums">
                  Error {ch.error.toFixed(3)} / Threshold {ch.threshold.toFixed(3)}
                </p>
              </article>
            );
          })}
        </section>
      ) : null}
    </div>
  );
}
