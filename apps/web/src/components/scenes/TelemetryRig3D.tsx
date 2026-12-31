"use client";

import { useFrame } from "@react-three/fiber";
import { useRef } from "react";
import type { Group } from "three";
import { SceneViewport } from "./SceneViewport";

function normalize(val: number | null | undefined, min: number, max: number): number {
  if (typeof val !== "number" || !Number.isFinite(val)) return 0.45;
  return Math.max(0.12, Math.min(1, (val - min) / (max - min)));
}

function verdictColor(verdict: string | null | undefined): string {
  if (!verdict || verdict === "normal") return "#157347";
  if (verdict === "weather_event") return "#6d28d9";
  if (verdict === "uncertain") return "#b45309";
  return "#c93326";
}

function RigMesh({
  tC,
  pHpa,
  rhPct,
  verdict,
  animate,
}: {
  tC?: number | null;
  pHpa?: number | null;
  rhPct?: number | null;
  verdict?: string | null;
  animate: boolean;
}) {
  const groupRef = useRef<Group>(null);
  const beaconRef = useRef<Group>(null);

  useFrame((state, delta) => {
    if (!animate) return;
    if (groupRef.current) {
      groupRef.current.rotation.y += delta * 0.35;
    }
    if (beaconRef.current) {
      beaconRef.current.position.y = 1.15 + Math.sin(state.clock.elapsedTime * 2.2) * 0.08;
    }
  });

  const hT = 0.4 + normalize(tC, -5, 52) * 1.4;
  const hP = 0.4 + normalize(pHpa, 680, 1025) * 1.4;
  const hRh = 0.4 + normalize(rhPct, 0, 100) * 1.4;
  const ringColor = verdictColor(verdict);

  return (
    <group ref={groupRef} position={[0, -0.75, 0]}>
      {/* Base instrument plate */}
      <mesh position={[0, 0, 0]}>
        <cylinderGeometry args={[1.65, 1.8, 0.16, 40]} />
        <meshStandardMaterial color="#e5e3da" roughness={0.75} />
      </mesh>
      <mesh position={[0, 0.09, 0]} rotation={[Math.PI / 2, 0, 0]}>
        <torusGeometry args={[1.55, 0.04, 12, 48]} />
        <meshStandardMaterial color={ringColor} roughness={0.35} />
      </mesh>

      {/* Temperature column */}
      <mesh position={[-0.7, hT / 2 + 0.08, 0]}>
        <boxGeometry args={[0.38, hT, 0.38]} />
        <meshStandardMaterial color="#c93326" roughness={0.3} metalness={0.18} />
      </mesh>

      {/* Pressure column */}
      <mesh position={[0, hP / 2 + 0.08, 0]}>
        <boxGeometry args={[0.38, hP, 0.38]} />
        <meshStandardMaterial color="#1d4ed8" roughness={0.3} metalness={0.18} />
      </mesh>

      {/* Humidity column */}
      <mesh position={[0.7, hRh / 2 + 0.08, 0]}>
        <boxGeometry args={[0.38, hRh, 0.38]} />
        <meshStandardMaterial color="#157347" roughness={0.3} metalness={0.18} />
      </mesh>

      {/* Floating verdict status ring */}
      <group ref={beaconRef} position={[0, 1.15, 0]}>
        <mesh rotation={[Math.PI / 2, 0, 0]}>
          <torusGeometry args={[1.15, 0.032, 12, 48]} />
          <meshStandardMaterial color={ringColor} roughness={0.3} metalness={0.25} />
        </mesh>
      </group>
    </group>
  );
}

export function TelemetryRig3D({
  tC,
  pHpa,
  rhPct,
  verdict,
  heightClass = "h-[260px] sm:h-[300px]",
}: {
  tC?: number | null;
  pHpa?: number | null;
  rhPct?: number | null;
  verdict?: string | null;
  heightClass?: string;
}) {
  return (
    <SceneViewport
      label={`3D telemetry rig showing T=${tC ?? "missing"} °C, P=${pHpa ?? "missing"} hPa, RH=${rhPct ?? "missing"}%, status ${verdict ?? "normal"}`}
      heightClass={heightClass}
      cameraPosition={[2.8, 2.2, 4.1]}
      fov={36}
      fallback={
        <div className="flex h-full w-full items-center justify-center bg-surface-muted text-xs font-semibold text-muted">
          T {tC ?? "—"} °C · P {pHpa ?? "—"} hPa · RH {rhPct ?? "—"}%
        </div>
      }
    >
      {({ animate }) => (
        <RigMesh tC={tC} pHpa={pHpa} rhPct={rhPct} verdict={verdict} animate={animate} />
      )}
    </SceneViewport>
  );
}
