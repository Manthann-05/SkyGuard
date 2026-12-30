"use client";

import { useEffect, useState } from "react";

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
type ScenarioId =
  "normal" | "temperature-spike" | "pressure-step" | "humidity-frozen" | "temperature-bias";
type Scenario = { id: ScenarioId; label: string; description: string };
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
    label: "Normal variation",
    description: "Smooth, simulated daily variation across all three channels.",
  },
  {
    id: "temperature-spike",
    label: "Temperature spike",
    description: "Injects a 12 °C spike into the final simulated reading.",
  },
  {
    id: "pressure-step",
    label: "Pressure step",
    description: "Adds a 20 hPa offset to the six latest simulated readings.",
  },
  {
    id: "humidity-frozen",
    label: "Frozen humidity",
    description: "Pins the final 12 simulated humidity readings to one value.",
  },
  {
    id: "temperature-bias",
    label: "Temperature step bias",
    description: "Adds a 3 °C offset to the eight latest simulated readings.",
  },
];

const CHANNELS = [
  { label: "Temperature", unit: "°C" },
  { label: "Station pressure", unit: "hPa" },
  { label: "Relative humidity", unit: "%" },
] as const;

function triple(value: unknown, name: string): Triple {
  if (
    !Array.isArray(value) ||
    value.length !== 3 ||
    value.some((entry) => typeof entry !== "number" || !Number.isFinite(entry))
  ) {
    throw new Error(`The exported model has invalid ${name} metadata.`);
  }
  const [first, second, third] = value;
  if (first === undefined || second === undefined || third === undefined) {
    throw new Error(`The exported model has incomplete ${name} metadata.`);
  }
  return [first, second, third];
}

function readModelMetadata(value: unknown): ModelMetadata {
  if (typeof value !== "object" || value === null) {
    throw new Error("The exported model metadata is not an object.");
  }
  const record = value as Record<string, unknown>;
  const means = triple(record.means, "means");
  const stds = triple(record.stds, "standard deviations");
  const channelThresholds = triple(record.channel_thresholds, "channel thresholds");
  if (
    typeof record.version !== "string" ||
    typeof record.err_threshold !== "number" ||
    !Number.isFinite(record.err_threshold) ||
    record.err_threshold <= 0 ||
    stds.some((value) => value <= 0) ||
    channelThresholds.some((value) => value <= 0) ||
    record.data_mode !== "simulated" ||
    JSON.stringify(record.input_shape) !== JSON.stringify([24, 3]) ||
    JSON.stringify(record.channel_order) !== JSON.stringify(["t_c", "p_hpa", "rh_pct"])
  ) {
    throw new Error("The exported model metadata does not match the supported L3 contract.");
  }
  return {
    version: record.version,
    means,
    stds,
    err_threshold: record.err_threshold,
    channel_thresholds: channelThresholds,
    data_mode: "simulated",
    input_shape: [24, 3],
    channel_order: ["t_c", "p_hpa", "rh_pct"],
  };
}

function scenarioWindow(metadata: ModelMetadata, scenario: ScenarioId): Float32Array {
  const rows: Triple[] = Array.from({ length: 24 }, (_, hour) => {
    const dailyCycle = (2 * Math.PI * (hour - 8)) / 24;
    const pressureCycle = (2 * Math.PI * hour) / 12;
    return [
      metadata.means[0] + metadata.stds[0] * 0.25 * Math.sin(dailyCycle),
      metadata.means[1] + metadata.stds[1] * 0.025 * Math.sin(pressureCycle),
      metadata.means[2] + metadata.stds[2] * 0.2 * Math.cos(dailyCycle),
    ];
  });

  if (scenario === "temperature-spike") {
    const latest = rows[23];
    if (!latest) throw new Error("Could not construct the simulated station window.");
    latest[0] += 12;
  } else if (scenario === "pressure-step") {
    for (const row of rows.slice(18)) row[1] += 20;
  } else if (scenario === "humidity-frozen") {
    const pinned = rows[11];
    if (!pinned) throw new Error("Could not construct the simulated station window.");
    for (const row of rows.slice(12)) row[2] = pinned[2];
  } else if (scenario === "temperature-bias") {
    for (const row of rows.slice(16)) row[0] += 3;
  }

  return new Float32Array(rows.flat());
}

function scoreReconstruction(
  input: Float32Array,
  reconstruction: Float32Array,
  metadata: ModelMetadata,
  inferenceMs: number,
): InferenceResult {
  const channels = CHANNELS.map((channel, channelIndex) => {
    const channelMean = metadata.means[channelIndex];
    const channelStd = metadata.stds[channelIndex];
    const threshold = metadata.channel_thresholds[channelIndex];
    const latestOffset = 23 * 3 + channelIndex;
    const latestInput = input[latestOffset];
    const latestReconstruction = reconstruction[latestOffset];
    if (
      channelMean === undefined ||
      channelStd === undefined ||
      threshold === undefined ||
      latestInput === undefined ||
      latestReconstruction === undefined
    ) {
      throw new Error("The exported model is missing a channel configuration.");
    }
    let fullSquaredError = 0;
    let tailSquaredError = 0;
    for (let hour = 0; hour < 24; hour += 1) {
      const offset = hour * 3 + channelIndex;
      const rawValue = input[offset];
      const reconstructedValue = reconstruction[offset];
      if (rawValue === undefined || reconstructedValue === undefined) {
        throw new Error("The ONNX model returned an incomplete reconstruction.");
      }
      const normalizedValue = (rawValue - channelMean) / channelStd;
      const difference = normalizedValue - reconstructedValue;
      const squaredError = difference * difference;
      fullSquaredError += squaredError;
      if (hour >= 18) tailSquaredError += squaredError;
    }
    const error = 0.4 * (fullSquaredError / 24) + 0.6 * (tailSquaredError / 6);
    return {
      label: channel.label,
      unit: channel.unit,
      latestInput,
      latestReconstruction: latestReconstruction * channelStd + channelMean,
      error,
      threshold,
      exceeded: error > threshold,
    };
  });
  const totalError = channels.reduce((sum, channel) => sum + channel.error, 0) / channels.length;
  return {
    totalError,
    totalThreshold: metadata.err_threshold,
    inferenceMs,
    channels,
  };
}

export function FaultLab() {
  const [loadState, setLoadState] = useState<LoadState>({ status: "loading" });
  const [runtime, setRuntime] = useState<RuntimeModule | null>(null);
  const [session, setSession] = useState<RuntimeSession | null>(null);
  const [metadata, setMetadata] = useState<ModelMetadata | null>(null);
  const [scenarioId, setScenarioId] = useState<ScenarioId>("normal");
  const [result, setResult] = useState<InferenceResult | null>(null);
  const [inferenceError, setInferenceError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    let activeSession: RuntimeSession | null = null;

    async function loadModel() {
      try {
        const [runtimeModule, metadataResponse] = await Promise.all([
          import("onnxruntime-web"),
          fetch("/models/l3_autoencoder.metadata.json"),
        ]);
        if (!metadataResponse.ok) {
          throw new Error(`Model metadata request failed (${metadataResponse.status}).`);
        }
        const modelMetadata = readModelMetadata(await metadataResponse.json());
        runtimeModule.env.wasm.numThreads = 1;
        runtimeModule.env.wasm.wasmPaths = {
          mjs: new URL("/onnxruntime/ort-wasm-simd-threaded.mjs", window.location.origin).href,
          wasm: new URL("/onnxruntime/ort-wasm-simd-threaded.wasm", window.location.origin).href,
        };
        const modelSession = await runtimeModule.InferenceSession.create(
          "/models/l3_autoencoder.onnx",
          { executionProviders: ["wasm"], graphOptimizationLevel: "all" },
        );
        if (
          !modelSession.inputNames.includes("raw_window") ||
          !modelSession.outputNames.includes("reconstruction")
        ) {
          await modelSession.release();
          throw new Error("The exported ONNX model has an unsupported input/output contract.");
        }
        if (cancelled) {
          await modelSession.release();
          return;
        }
        activeSession = modelSession;
        setRuntime(runtimeModule);
        setSession(modelSession);
        setMetadata(modelMetadata);
        setLoadState({ status: "ready" });
      } catch (error) {
        if (!cancelled) {
          setLoadState({
            status: "error",
            message: error instanceof Error ? error.message : "The ONNX model could not be loaded.",
          });
        }
      }
    }

    void loadModel();
    return () => {
      cancelled = true;
      if (activeSession) void activeSession.release();
    };
  }, []);

  useEffect(() => {
    if (!runtime || !session || !metadata) return;
    const activeRuntime = runtime;
    const activeSession = session;
    const activeMetadata = metadata;
    let cancelled = false;
    const input = scenarioWindow(activeMetadata, scenarioId);
    setResult(null);
    setInferenceError(null);

    async function runInference() {
      try {
        const startedAt = performance.now();
        const inputTensor = new activeRuntime.Tensor("float32", input, [1, 24, 3]);
        const outputs = await activeSession.run({ raw_window: inputTensor });
        const inferenceMs = performance.now() - startedAt;
        const output = outputs.reconstruction;
        if (
          !output ||
          !(output.data instanceof Float32Array) ||
          output.dims.join(",") !== "1,24,3"
        ) {
          throw new Error("ONNX inference returned an invalid reconstruction tensor.");
        }
        if (!cancelled) {
          setResult(scoreReconstruction(input, output.data, activeMetadata, inferenceMs));
        }
      } catch (error) {
        if (!cancelled) {
          setInferenceError(
            error instanceof Error ? error.message : "ONNX inference could not be completed.",
          );
        }
      }
    }

    void runInference();
    return () => {
      cancelled = true;
    };
  }, [metadata, runtime, scenarioId, session]);

  const selectedScenario = SCENARIOS.find((scenario) => scenario.id === scenarioId);

  return (
    <div className="space-y-8">
      <header className="border-b-2 border-ink pb-7">
        <p className="mb-3 text-xs font-bold uppercase tracking-[0.18em] text-isobar">
          Learning / Interactive model lab
        </p>
        <h1 className="display-wdth text-4xl font-bold tracking-tight sm:text-6xl">Fault Lab</h1>
        <p className="mt-3 max-w-2xl text-sm leading-6 text-ink/75 sm:text-base">
          Change a simulated 24-hour station window and run the exported L3 autoencoder directly in
          your browser. Inspect reconstruction error by channel.
        </p>
        <p className="mt-4 inline-flex min-h-8 items-center border-2 border-occluded px-3 text-xs font-bold uppercase tracking-wider text-occluded">
          Simulated model and inputs
        </p>
      </header>

      <section aria-labelledby="scenario-heading" className="space-y-4">
        <div>
          <p className="text-xs font-bold uppercase tracking-[0.15em] text-isobar">01 / Inject</p>
          <h2 id="scenario-heading" className="mt-1 text-2xl font-bold">
            Choose a simulated scenario
          </h2>
        </div>
        <div className="flex flex-wrap gap-3">
          {SCENARIOS.map((scenario) => (
            <button
              key={scenario.id}
              type="button"
              onClick={() => setScenarioId(scenario.id)}
              aria-pressed={scenario.id === scenarioId}
              className={[
                "min-h-11 rounded-[6px] border-2 border-ink px-4 text-sm font-semibold",
                "focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-isobar",
                scenario.id === scenarioId
                  ? "bg-isobar text-white"
                  : "bg-chart text-ink hover:border-isobar",
              ].join(" ")}
            >
              {scenario.label}
            </button>
          ))}
        </div>
        <p className="max-w-3xl text-sm leading-6 text-ink/75">
          {selectedScenario?.description ?? "Selected simulated scenario."}
        </p>
      </section>

      <section aria-labelledby="inference-heading" className="space-y-4">
        <div className="flex flex-wrap items-end justify-between gap-3">
          <div>
            <p className="text-xs font-bold uppercase tracking-[0.15em] text-isobar">
              02 / Inspect
            </p>
            <h2 id="inference-heading" className="mt-1 text-2xl font-bold">
              L3 reconstruction signal
            </h2>
          </div>
          {metadata && (
            <p className="text-xs font-semibold text-ink/70">
              {metadata.version} · Inference runs locally in this browser
            </p>
          )}
        </div>
        {loadState.status === "loading" && (
          <p role="status" className="border border-ink/40 bg-chart p-5 text-sm text-ink/75">
            Loading ONNX model and browser runtime…
          </p>
        )}
        {loadState.status === "error" && (
          <div role="alert" className="border-2 border-warm-front bg-chart p-5">
            <p className="font-semibold">Could not load the ONNX model</p>
            <p className="mt-1 text-sm">{loadState.message}</p>
          </div>
        )}
        {inferenceError && (
          <div role="alert" className="border-2 border-warm-front bg-chart p-5">
            <p className="font-semibold">Browser inference failed</p>
            <p className="mt-1 text-sm">{inferenceError}</p>
          </div>
        )}
        {loadState.status === "ready" && !result && !inferenceError && (
          <p role="status" className="border border-ink/40 bg-chart p-5 text-sm text-ink/75">
            Running simulated scenario through the ONNX model…
          </p>
        )}
        {result && (
          <div className="grid gap-4 lg:grid-cols-[minmax(0,1.35fr)_minmax(280px,0.65fr)]">
            <div className="border-2 border-ink bg-chart p-5">
              <p className="text-xs font-bold uppercase tracking-wider text-ink/70">
                Simulated channel reconstruction errors
              </p>
              <div className="mt-4 space-y-5">
                {result.channels.map((channel) => (
                  <div key={channel.label}>
                    <div className="flex flex-wrap justify-between gap-2 text-sm">
                      <span className="font-semibold">{channel.label}</span>
                      <span className="tabular-nums">
                        Error {channel.error.toFixed(3)} · Threshold {channel.threshold.toFixed(3)}
                      </span>
                    </div>
                    <p className="tabular-nums mt-1 text-xs text-ink/75">
                      Latest simulated input {channel.latestInput.toFixed(1)} {channel.unit} ·
                      Reconstructed {channel.latestReconstruction.toFixed(1)} {channel.unit}
                    </p>
                    <progress
                      className="mt-2 h-3 w-full accent-isobar"
                      max={Math.max(channel.threshold * 1.5, 0.001)}
                      value={Math.min(channel.error, channel.threshold * 1.5)}
                      aria-label={`${channel.label} reconstruction error ${channel.error.toFixed(3)} ${channel.unit}; threshold ${channel.threshold.toFixed(3)}`}
                    />
                    <p className="mt-1 text-xs font-semibold">
                      {channel.exceeded ? "Above channel threshold" : "Within channel threshold"}
                    </p>
                  </div>
                ))}
              </div>
            </div>
            <aside className="border-l-4 border-occluded bg-chart p-5">
              <p className="text-xs font-bold uppercase tracking-wider text-ink/70">
                Combined L3 score
              </p>
              <p className="tabular-nums mt-2 text-4xl font-bold">{result.totalError.toFixed(3)}</p>
              <p className="mt-1 text-sm text-ink/75">
                Model threshold {result.totalThreshold.toFixed(3)}
              </p>
              <p className="tabular-nums mt-2 text-xs text-ink/70">
                Browser inference: {result.inferenceMs.toFixed(1)} ms
              </p>
              <p className="mt-4 font-semibold">
                {result.totalError > result.totalThreshold
                  ? "Reconstruction error exceeds the L3 threshold."
                  : "Reconstruction error is within the L3 threshold."}
              </p>
            </aside>
          </div>
        )}
      </section>

      <aside className="border-t border-ink/40 pt-5 text-sm leading-6 text-ink/75">
        This demo uses simulated station windows and a model trained on simulated data. The L3
        reconstruction signal is one cascade layer, not a complete L0–L5 verdict, live station
        reading, or operational alert. A scenario describes the input mutation, not a guaranteed
        detection; the threshold status shown above is the model output.
      </aside>
    </div>
  );
}
