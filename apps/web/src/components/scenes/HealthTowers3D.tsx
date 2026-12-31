"use client";

import { useFrame } from "@react-three/fiber";
import { useRef } from "react";
import type { Group } from "three";
import type { SensorHealth } from "@/lib/api";
import { SceneViewport } from "./SceneViewport";

function HealthMatrixMesh({ items, animate }: { items: SensorHealth[]; animate: boolean }) {
  const groupRef = useRef<Group>(null);

  useFrame((state) => {
    if (!animate || !groupRef.current) return;
    groupRef.current.rotation.y = Math.sin(state.clock.elapsedTime * 0.25) * 0.35 - 0.35;
  });

  const sample = items.slice(0, 12);

  return (
    <group ref={groupRef} position={[0, -0.8, 0]} rotation={[0.12, -0.35, 0]}>
      <mesh position={[0, -0.08, 0]}>
        <boxGeometry args={[4.6, 0.16, 1.9]} />
        <meshStandardMaterial color="#e5e3da" roughness={0.85} />
      </mesh>
      {sample.map((item, idx) => {
        const x = -1.9 + idx * 0.35;
        const h = 0.25 + (item.score / 100) * 1.65;
        const color = item.score < 70 ? "#c93326" : item.score < 90 ? "#1d4ed8" : "#157347";
        return (
          <group key={`${item.station_id}-${item.parameter}-${idx}`} position={[x, 0, 0]}>
            <mesh position={[0, h / 2, 0]}>
              <boxGeometry args={[0.24, h, 0.72]} />
              <meshStandardMaterial color={color} roughness={0.35} metalness={0.18} />
            </mesh>
            <mesh position={[0, h + 0.04, 0]}>
              <boxGeometry args={[0.26, 0.05, 0.76]} />
              <meshStandardMaterial color="#111820" roughness={0.4} />
            </mesh>
          </group>
        );
      })}
    </group>
  );
}

export function HealthTowers3D({
  items,
  heightClass = "h-[240px] sm:h-[280px]",
}: {
  items: SensorHealth[];
  heightClass?: string;
}) {
  return (
    <SceneViewport
      label={`3D bar matrix of ${items.length} ranked sensor health scores`}
      heightClass={heightClass}
      cameraPosition={[0, 2.5, 5.2]}
      fov={35}
      fallback={
        <div className="flex h-full w-full items-center justify-center bg-surface-muted text-xs font-semibold text-muted">
          {items.length} sensor health snapshots
        </div>
      }
    >
      {({ animate }) => <HealthMatrixMesh items={items} animate={animate} />}
    </SceneViewport>
  );
}
