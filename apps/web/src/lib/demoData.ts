import type {
  Alert,
  HealthStatus,
  ModelInfo,
  SensorHealth,
  SeriesPoint,
  Station,
  StationSeries,
} from "@/lib/api";

/**
 * Deterministic synthetic demo dataset mirroring SkyGuard's Indian reference AWS network.
 * ALWAYS explicitly flagged `simulated: true` and displayed under a "Simulated demo data"
 * badge whenever the live API is unreachable, cold-starting, or empty.
 */

export const DEMO_ANCHOR_ISO = "2026-12-31T09:00:00Z";
const ANCHOR_MS = Date.parse(DEMO_ANCHOR_ISO);

export const DEMO_STATIONS: Station[] = (
  [
    {
      id: "IND-DEL-MUNG",
      name: "Delhi Mungeshpur",
      lat: 28.798,
      lon: 77.019,
      elevation_m: 215,
      cadence_s: 3600,
      pressure_type: "station",
      region: "plains",
    },
    {
      id: "IND-DEL-SAFD",
      name: "New Delhi Safdarjung",
      lat: 28.5844,
      lon: 77.2058,
      elevation_m: 216,
      cadence_s: 3600,
      pressure_type: "station",
      region: "plains",
    },
    {
      id: "IND-DEL-PALM",
      name: "New Delhi Palam",
      lat: 28.5665,
      lon: 77.1031,
      elevation_m: 233,
      cadence_s: 3600,
      pressure_type: "station",
      region: "plains",
    },
    {
      id: "IND-HR-GUR",
      name: "Gurugram AWS",
      lat: 28.4595,
      lon: 77.0266,
      elevation_m: 217,
      cadence_s: 3600,
      pressure_type: "station",
      region: "plains",
    },
    {
      id: "IND-MH-MUMB",
      name: "Mumbai Santacruz",
      lat: 19.0896,
      lon: 72.8656,
      elevation_m: 14,
      cadence_s: 3600,
      pressure_type: "station",
      region: "coast",
    },
    {
      id: "IND-KL-KOCH",
      name: "Kochi Naval Base",
      lat: 9.9467,
      lon: 76.2653,
      elevation_m: 3,
      cadence_s: 3600,
      pressure_type: "station",
      region: "coast",
    },
    {
      id: "IND-TN-CHEN",
      name: "Chennai Meenambakkam",
      lat: 12.9941,
      lon: 80.1709,
      elevation_m: 16,
      cadence_s: 3600,
      pressure_type: "station",
      region: "coast",
    },
    {
      id: "IND-GJ-DWAK",
      name: "Dwarka Coast",
      lat: 22.2442,
      lon: 68.9685,
      elevation_m: 11,
      cadence_s: 3600,
      pressure_type: "station",
      region: "coast",
    },
    {
      id: "IND-WB-KOLK",
      name: "Kolkata Dum Dum",
      lat: 22.6547,
      lon: 88.4467,
      elevation_m: 6,
      cadence_s: 3600,
      pressure_type: "station",
      region: "plains",
    },
    {
      id: "IND-RJ-JAIS",
      name: "Jaisalmer",
      lat: 26.8887,
      lon: 70.865,
      elevation_m: 229,
      cadence_s: 3600,
      pressure_type: "station",
      region: "desert",
    },
    {
      id: "IND-RJ-CHUR",
      name: "Churu",
      lat: 28.292,
      lon: 74.9672,
      elevation_m: 291,
      cadence_s: 3600,
      pressure_type: "station",
      region: "desert",
    },
    {
      id: "IND-RJ-JODH",
      name: "Jodhpur",
      lat: 26.2511,
      lon: 73.0489,
      elevation_m: 219,
      cadence_s: 3600,
      pressure_type: "station",
      region: "desert",
    },
    {
      id: "IND-HP-SHIM",
      name: "Shimla",
      lat: 31.1048,
      lon: 77.1734,
      elevation_m: 2202,
      cadence_s: 3600,
      pressure_type: "station",
      region: "hills",
    },
    {
      id: "IND-LA-LEH",
      name: "Leh Kushok Bakula",
      lat: 34.1359,
      lon: 77.5465,
      elevation_m: 3256,
      cadence_s: 3600,
      pressure_type: "station",
      region: "hills",
    },
    {
      id: "IND-ML-SHIL",
      name: "Shillong",
      lat: 25.5788,
      lon: 91.8933,
      elevation_m: 1598,
      cadence_s: 3600,
      pressure_type: "station",
      region: "hills",
    },
    {
      id: "IND-TN-OOTY",
      name: "Udhagamandalam (Ooty)",
      lat: 11.4102,
      lon: 76.695,
      elevation_m: 2249,
      cadence_s: 3600,
      pressure_type: "station",
      region: "hills",
    },
  ] as const
).map((station) => ({ ...station, simulated: true }));

function hourIso(hoursAgo: number): string {
  return new Date(ANCHOR_MS - hoursAgo * 3_600_000).toISOString();
}

function deterministicNoise(seed: number): number {
  const x = Math.sin(seed * 127.1 + 311.7) * 43758.5453123;
  return (x - Math.floor(x)) * 2 - 1;
}

export const DEMO_ALERTS: Alert[] = [
  {
    id: "demo-alert-01",
    verdict_id: "demo-verdict-01",
    status: "open",
    opened_at: hourIso(1),
    closed_at: null,
    verdict: {
      id: "demo-verdict-01",
      station_id: "IND-DEL-MUNG",
      ts: hourIso(1),
      class: "step_bias",
      confidence: 0.91,
      severity_score: 6.8,
      severity_level: "critical",
      parameters: ["t_c"],
      layer_scores: { L0: 0, L1: 0.12, L2: 0.84, L3: 0.72, L4: 0.93, L5: 0.91 },
      evidence: [
        { layer: "L4", code: "NEIGHBOUR_DISAGREE", value: 4.1, parameter: "t_c" },
        { layer: "L3", code: "AE_RECON_ERROR_HIGH", value: 1.48, parameter: "t_c" },
      ],
      explanation:
        "Temperature is 4.1 °C above 3 nearby Delhi stations while pressure and humidity match them — likely local sensor step bias during a real heatwave.",
      model_version: "2026.12.p4-l0l5",
      simulated: true,
      created_at: hourIso(1),
    },
  },
  {
    id: "demo-alert-02",
    verdict_id: "demo-verdict-02",
    status: "open",
    opened_at: hourIso(2),
    closed_at: null,
    verdict: {
      id: "demo-verdict-02",
      station_id: "IND-RJ-JAIS",
      ts: hourIso(2),
      class: "spike",
      confidence: 0.96,
      severity_score: 5.9,
      severity_level: "critical",
      parameters: ["t_c"],
      layer_scores: { L0: 0, L1: 0.96, L2: 0.91, L3: 0.83, L4: 0.94, L5: 0.96 },
      evidence: [
        { layer: "L1", code: "ROC_TEMP_SPIKE", value: 11.4, parameter: "t_c" },
        { layer: "L4", code: "NEIGHBOUR_DISAGREE", value: 10.8, parameter: "t_c" },
      ],
      explanation: "Temperature jumped +11.4 °C in 1 hour while Jodhpur and Barmer stayed steady.",
      model_version: "2026.12.p4-l0l5",
      simulated: true,
      created_at: hourIso(2),
    },
  },
  {
    id: "demo-alert-03",
    verdict_id: "demo-verdict-03",
    status: "open",
    opened_at: hourIso(4),
    closed_at: null,
    verdict: {
      id: "demo-verdict-03",
      station_id: "IND-TN-CHEN",
      ts: hourIso(4),
      class: "frozen",
      confidence: 0.89,
      severity_score: 4.1,
      severity_level: "warning",
      parameters: ["p_hpa"],
      layer_scores: { L0: 0, L1: 0.92, L2: 0.35, L3: 0.44, L4: 0.52, L5: 0.89 },
      evidence: [{ layer: "L1", code: "FROZEN_RUN", value: 9, parameter: "p_hpa" }],
      explanation:
        "Station pressure held identical for 9 consecutive hours beyond the 0.1 hPa resolution persistence limit.",
      model_version: "2026.12.p4-l0l5",
      simulated: true,
      created_at: hourIso(4),
    },
  },
  {
    id: "demo-alert-04",
    verdict_id: "demo-verdict-04",
    status: "open",
    opened_at: hourIso(6),
    closed_at: null,
    verdict: {
      id: "demo-verdict-04",
      station_id: "IND-WB-KOLK",
      ts: hourIso(6),
      class: "weather_event",
      confidence: 0.88,
      severity_score: 0.0,
      severity_level: "info",
      parameters: ["p_hpa", "rh_pct"],
      layer_scores: { L0: 0, L1: 0.15, L2: 0.72, L3: 0.18, L4: 0.86, L5: 0.12 },
      evidence: [
        { layer: "L4", code: "NEIGHBOUR_COHERENT_EVENT", value: -9.8, parameter: "p_hpa" },
      ],
      explanation:
        "Pressure fell 9.8 hPa coherently across coastal Bay of Bengal stations — classified as a genuine weather event, not a sensor fault.",
      model_version: "2026.12.p4-l0l5",
      simulated: true,
      created_at: hourIso(6),
    },
  },
  {
    id: "demo-alert-05",
    verdict_id: "demo-verdict-05",
    status: "open",
    opened_at: hourIso(9),
    closed_at: null,
    verdict: {
      id: "demo-verdict-05",
      station_id: "IND-HP-SHIM",
      ts: hourIso(9),
      class: "drift",
      confidence: 0.82,
      severity_score: 3.4,
      severity_level: "warning",
      parameters: ["t_c"],
      layer_scores: { L0: 0, L1: 0, L2: 0.68, L3: 0.56, L4: 0.74, L5: 0.82 },
      evidence: [{ layer: "L2", code: "TEMPORAL_SUSTAINED_OFFSET", value: 2.3, parameter: "t_c" }],
      explanation: "Temperature residual has drifted upward at +0.14 °C/day over the past 11 days.",
      model_version: "2026.12.p4-l0l5",
      simulated: true,
      created_at: hourIso(9),
    },
  },
  {
    id: "demo-alert-06",
    verdict_id: "demo-verdict-06",
    status: "open",
    opened_at: hourIso(12),
    closed_at: null,
    verdict: {
      id: "demo-verdict-06",
      station_id: "IND-ML-SHIL",
      ts: hourIso(12),
      class: "noise_burst",
      confidence: 0.84,
      severity_score: 3.8,
      severity_level: "warning",
      parameters: ["rh_pct"],
      layer_scores: { L0: 0, L1: 0, L2: 0.28, L3: 0.84, L4: 0.61, L5: 0.84 },
      evidence: [
        { layer: "L3", code: "MULTIVARIATE_NOISE_BURST", value: 4.2, parameter: "rh_pct" },
      ],
      explanation:
        "Relative humidity exhibited a 4.2x high-frequency variance burst detected by the 24 h autoencoder window.",
      model_version: "2026.12.p4-l0l5",
      simulated: true,
      created_at: hourIso(12),
    },
  },
  {
    id: "demo-alert-07",
    verdict_id: "demo-verdict-07",
    status: "open",
    opened_at: hourIso(14),
    closed_at: null,
    verdict: {
      id: "demo-verdict-07",
      station_id: "IND-LA-LEH",
      ts: hourIso(14),
      class: "uncertain",
      confidence: 0.51,
      severity_score: 1.9,
      severity_level: "info",
      parameters: ["t_c"],
      layer_scores: { L0: 0, L1: 0, L2: 0.55, L3: 0.42, L4: 0.0, L5: 0.51 },
      evidence: [{ layer: "L4", code: "NO_NEIGHBOURS_ONLINE", value: 0 }],
      explanation:
        "Temperature deviated from expected harmonic baseline, but no nearby highland stations are online to confirm — marked uncertain.",
      model_version: "2026.12.p4-l0l5",
      simulated: true,
      created_at: hourIso(14),
    },
  },
  {
    id: "demo-alert-08",
    verdict_id: "demo-verdict-08",
    status: "open",
    opened_at: hourIso(18),
    closed_at: null,
    verdict: {
      id: "demo-verdict-08",
      station_id: "IND-GJ-DWAK",
      ts: hourIso(18),
      class: "comm_gap",
      confidence: 0.99,
      severity_score: 5.1,
      severity_level: "critical",
      parameters: ["t_c", "p_hpa", "rh_pct"],
      layer_scores: { L0: 1, L1: 0, L2: 0, L3: 0, L4: 0, L5: 0.99 },
      evidence: [{ layer: "L0", code: "COMM_GAP_ALL_MISSING", value: 3 }],
      explanation: "All three sensor parameters (T, P, RH) dropped out for this timestamp.",
      model_version: "2026.12.p4-l0l5",
      simulated: true,
      created_at: hourIso(18),
    },
  },
];

export const DEMO_SENSOR_HEALTH: SensorHealth[] = (
  [
    {
      station_id: "IND-DEL-MUNG",
      parameter: "t_c",
      day: "2026-12-31",
      score: 48.2,
      drift_rate: 0.214,
      days_to_oot_low: 0,
      days_to_oot_high: 3,
    },
    {
      station_id: "IND-TN-CHEN",
      parameter: "p_hpa",
      day: "2026-12-31",
      score: 58.6,
      drift_rate: 0.0,
      days_to_oot_low: null,
      days_to_oot_high: null,
    },
    {
      station_id: "IND-RJ-JAIS",
      parameter: "t_c",
      day: "2026-12-31",
      score: 63.4,
      drift_rate: 0.088,
      days_to_oot_low: 19,
      days_to_oot_high: 28,
    },
    {
      station_id: "IND-HP-SHIM",
      parameter: "t_c",
      day: "2026-12-31",
      score: 69.1,
      drift_rate: 0.142,
      days_to_oot_low: 9,
      days_to_oot_high: 15,
    },
    {
      station_id: "IND-ML-SHIL",
      parameter: "rh_pct",
      day: "2026-12-31",
      score: 71.8,
      drift_rate: 0.19,
      days_to_oot_low: 32,
      days_to_oot_high: 48,
    },
    {
      station_id: "IND-GJ-DWAK",
      parameter: "p_hpa",
      day: "2026-12-31",
      score: 76.5,
      drift_rate: null,
      days_to_oot_low: null,
      days_to_oot_high: null,
    },
    {
      station_id: "IND-LA-LEH",
      parameter: "t_c",
      day: "2026-12-31",
      score: 81.2,
      drift_rate: 0.041,
      days_to_oot_low: null,
      days_to_oot_high: null,
    },
    {
      station_id: "IND-MH-MUMB",
      parameter: "rh_pct",
      day: "2026-12-31",
      score: 88.4,
      drift_rate: null,
      days_to_oot_low: null,
      days_to_oot_high: null,
    },
    {
      station_id: "IND-DEL-SAFD",
      parameter: "t_c",
      day: "2026-12-31",
      score: 94.7,
      drift_rate: 0.012,
      days_to_oot_low: null,
      days_to_oot_high: null,
    },
    {
      station_id: "IND-DEL-PALM",
      parameter: "p_hpa",
      day: "2026-12-31",
      score: 96.1,
      drift_rate: null,
      days_to_oot_low: null,
      days_to_oot_high: null,
    },
    {
      station_id: "IND-KL-KOCH",
      parameter: "rh_pct",
      day: "2026-12-31",
      score: 93.8,
      drift_rate: null,
      days_to_oot_low: null,
      days_to_oot_high: null,
    },
    {
      station_id: "IND-TN-OOTY",
      parameter: "t_c",
      day: "2026-12-31",
      score: 95.3,
      drift_rate: null,
      days_to_oot_low: null,
      days_to_oot_high: null,
    },
    {
      station_id: "IND-RJ-JODH",
      parameter: "t_c",
      day: "2026-12-31",
      score: 92.6,
      drift_rate: null,
      days_to_oot_low: null,
      days_to_oot_high: null,
    },
    {
      station_id: "IND-WB-KOLK",
      parameter: "p_hpa",
      day: "2026-12-31",
      score: 91.4,
      drift_rate: null,
      days_to_oot_low: null,
      days_to_oot_high: null,
    },
  ] as const
).map((item) => ({ ...item, simulated: true }));

export const DEMO_MODEL_INFO: ModelInfo = {
  model_version: "2026.12.p4-l0l5",
  phase: "phase-4-intelligence",
  status: "l0_l5_active",
  cascade_layers: ["L0", "L1", "L2", "L3", "L4", "L5"],
  parity_scope: ["L0", "L1", "L3"],
  metrics: {
    data_mode: "simulated",
    simulated: true,
    test_temporal_2024: { tp: 141, fp: 1712, fn: 1, precision: 0.0761, recall: 0.993, f1: 0.1414 },
    test_spatial_held_out_2024: {
      tp: 35,
      fp: 389,
      fn: 1,
      precision: 0.0825,
      recall: 0.9722,
      f1: 0.1522,
    },
    drift_cusum_check: {
      target_rate_per_day: 0.1,
      target_max_days: 14.0,
      trials: 10,
      detected: 10,
      median_days: 2.94,
      max_days: 4.96,
    },
  },
};

export const DEMO_HEALTHZ: HealthStatus = {
  status: "demo",
  service: "skyguard-demo-snapshot",
  model_version: "2026.12.p4-l0l5",
  database: "simulated",
  ts: DEMO_ANCHOR_ISO,
};

function regimeClimate(region: string | null | undefined, elevM: number) {
  switch (region) {
    case "coast":
      return { meanT: 28.8, ampT: 2.9, meanP: 1011.2, meanRh: 81, ampRh: 10 };
    case "desert":
      return { meanT: 24.5, ampT: 9.2, meanP: 989.5, meanRh: 29, ampRh: 15 };
    case "hills": {
      const pBase = 1013.25 * Math.pow(1 - 2.25577e-5 * Math.min(elevM, 5000), 5.25588);
      return { meanT: elevM > 2800 ? 1.5 : 11.4, ampT: 5.5, meanP: pBase, meanRh: 64, ampRh: 14 };
    }
    default: {
      const pBase = 1013.25 * Math.pow(1 - 2.25577e-5 * Math.min(elevM, 1000), 5.25588);
      return { meanT: 19.6, ampT: 7.4, meanP: pBase, meanRh: 54, ampRh: 18 };
    }
  }
}

export function buildDemoStationSeries(stationId: string, count = 72): StationSeries {
  const station = DEMO_STATIONS.find((s) => s.id === stationId) ?? DEMO_STATIONS[0]!;
  const clim = regimeClimate(station.region, station.elevation_m);
  const seedBase = station.id.split("").reduce((acc, ch) => acc + ch.charCodeAt(0), 0);

  const points: SeriesPoint[] = [];
  for (let i = 0; i < count; i += 1) {
    const hoursAgo = count - 1 - i;
    const ts = hourIso(hoursAgo);
    const hour = new Date(ts).getUTCHours() + station.lon / 15;

    const diurnal = Math.sin(((hour - 8.5) * 2 * Math.PI) / 24);
    const tide12 = 1.6 * Math.cos(((hour - 10) * 2 * Math.PI) / 12);
    const nT = deterministicNoise(seedBase + i * 1.3) * 0.45;
    const nP = deterministicNoise(seedBase + i * 2.1 + 7) * 0.25;
    const nRh = deterministicNoise(seedBase + i * 3.7 + 13) * 2.1;

    let t: number | null = Number((clim.meanT + clim.ampT * diurnal + nT).toFixed(1));
    let p: number | null = Number((clim.meanP + tide12 + nP).toFixed(1));
    let rh: number | null = Number(
      Math.max(8, Math.min(100, clim.meanRh - clim.ampRh * diurnal + nRh)).toFixed(1),
    );
    let verdict: SeriesPoint["verdict_class"] = "normal";
    let confidence = 0.91;
    let severity: SeriesPoint["severity_level"] = "info";
    let explanation = "Passed physics, harmonic baseline, autoencoder, and spatial checks.";
    let impT: number | null = null;
    let impP: number | null = null;
    let impRh: number | null = null;

    // Characteristic station stories matching DEMO_ALERTS
    if (station.id === "IND-DEL-MUNG" && i >= count - 12) {
      impT = t;
      t = Number((t + 4.1).toFixed(1));
      verdict = "step_bias";
      confidence = 0.91;
      severity = "critical";
      explanation =
        "Temperature is 4.1 °C above 3 nearby Delhi stations while pressure and humidity match.";
    } else if (station.id === "IND-RJ-JAIS" && i === count - 3) {
      impT = t;
      t = Number((t + 11.4).toFixed(1));
      verdict = "spike";
      confidence = 0.96;
      severity = "critical";
      explanation = "Sudden +11.4 °C single-hour spike flagged by L1 physics and L4 spatial.";
    } else if (station.id === "IND-TN-CHEN" && i >= count - 10) {
      impP = p;
      p = 1011.4;
      verdict = "frozen";
      confidence = 0.89;
      severity = "warning";
      explanation = "Station pressure held flat beyond the resolution-aware persistence limit.";
    } else if (station.id === "IND-GJ-DWAK" && i >= count - 19 && i <= count - 17) {
      impT = t;
      impP = p;
      impRh = rh;
      t = null;
      p = null;
      rh = null;
      verdict = "comm_gap";
      confidence = 0.99;
      severity = "critical";
      explanation =
        "All three sensor channels missing; inverse-variance imputations stored beside.";
    } else if (station.id === "IND-WB-KOLK" && i >= count - 10 && i <= count - 4) {
      p = Number((p - 8.5 * Math.sin(((i - (count - 10)) / 6) * Math.PI)).toFixed(1));
      rh = Math.min(99.5, Number((rh + 12).toFixed(1)));
      verdict = "weather_event";
      confidence = 0.88;
      severity = "info";
      explanation = "Coherent coastal pressure dip confirmed across neighbouring stations.";
    } else if (station.id === "IND-HP-SHIM" && i >= count - 20) {
      const driftDelta = ((i - (count - 20)) / 20) * 2.4;
      impT = t;
      t = Number((t + driftDelta).toFixed(1));
      verdict = "drift";
      confidence = 0.82;
      severity = "warning";
      explanation = "Sustained positive temperature drift detected by CUSUM residuals.";
    } else if (station.id === "IND-ML-SHIL" && i >= count - 14) {
      impRh = rh;
      rh = Number(Math.max(10, Math.min(100, rh + (i % 2 === 0 ? 18 : -17))).toFixed(1));
      verdict = "noise_burst";
      confidence = 0.84;
      severity = "warning";
      explanation = "High-frequency variance burst detected across the 24 h autoencoder window.";
    } else if (station.id === "IND-KL-KOCH" && i >= count - 16) {
      rh = 99.0;
      verdict = "normal";
      confidence = 0.87;
      explanation =
        "Monsoon RH saturation near 99%, while T and P remain active — not flagged frozen.";
    }

    points.push({
      ts,
      t_c: t,
      p_hpa: p,
      rh_pct: rh,
      pressure_type: station.pressure_type,
      source: "skyguard_demo_simulator",
      simulated: true,
      verdict_class: verdict,
      confidence,
      severity_level: severity,
      explanation,
      imputed_t_c: impT,
      imputed_p_hpa: impP,
      imputed_rh_pct: impRh,
    });
  }

  return {
    station_id: station.id,
    count: points.length,
    points,
  };
}

export function resolveDemoData(path: string): unknown {
  const clean = path.split("?")[0] ?? path;
  if (clean === "/stations") return DEMO_STATIONS;
  if (clean === "/alerts") {
    const query = new URLSearchParams(path.split("?")[1] ?? "");
    const sid = query.get("station_id");
    return sid ? DEMO_ALERTS.filter((a) => a.verdict.station_id === sid) : DEMO_ALERTS;
  }
  if (clean === "/health/sensors") return DEMO_SENSOR_HEALTH;
  if (clean === "/models/current") return DEMO_MODEL_INFO;
  if (clean === "/healthz") return DEMO_HEALTHZ;
  if (clean.startsWith("/stations/") && clean.endsWith("/series")) {
    const rawId = clean.slice("/stations/".length, -"/series".length);
    return buildDemoStationSeries(decodeURIComponent(rawId));
  }
  if (clean.startsWith("/stations/")) {
    const rawId = decodeURIComponent(clean.slice("/stations/".length));
    return DEMO_STATIONS.find((s) => s.id === rawId) ?? DEMO_STATIONS[0];
  }
  return null;
}
