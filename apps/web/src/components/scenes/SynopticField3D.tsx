"use client";

import { useFrame } from "@react-three/fiber";
import { useMemo, useRef } from "react";
import type { Group } from "three";
import type { Station } from "@/lib/api";
import { SceneViewport } from "./SceneViewport";

function mapStationToPlane(station: Station): [number, number] {
  // Center India geographic bounding box (lat 8..35, lon 68..94) on a 4.6 x 4.6 drafting slab
  const x = ((station.lon - 80.5) / 13.5) * 2.1;
  const z = -((station.lat - 21.5) / 13.5) * 2.1;
  return [Math.max(-2.1, Math.min(2.1, x)), Math.max(-2.1, Math.min(2.1, z))];
}

function SynopticFieldMesh({
  stations,
  faultStationId,
  animate,
}: {
  stations: Station[];
  faultStationId?: string;
  animate: boolean;
}) {
  const groupRef = useRef<Group>(null);

  useFrame((state, delta) => {
    if (!animate || !groupRef.current) return;
    groupRef.current.rotation.y = Math.sin(state.clock.elapsedTime * 0.22) * 0.22 - 0.18;
    void delta;
  });

  const nodes = useMemo(() => {
    return stations.slice(0, 18).map((station) => {
      const [x, z] = mapStationToPlane(station);
      const isFault = station.id === faultStationId;
      const elevHeight = 0.22 + Math.min(1.0, station.elevation_m / 2600) * 0.72;
      return { station, x, z, isFault, height: isFault ? 1.18 : elevHeight };
    });
  }, [stations, faultStationId]);

  const faultNode = nodes.find((n) => n.isFault);

  return (
    <group ref={groupRef} rotation={[0.12, -0.18, 0]} position={[0, -0.25, 0]}>
      {/* Architectural relief slab */}
      <mesh position={[0, -0.12, 0]}>
        <boxGeometry args={[5.2, 0.24, 5.2]} />
        <meshStandardMaterial color="#e5e3da" roughness={0.85} />
      </mesh>
      <mesh position={[0, 0.01, 0]}>
        <boxGeometry args={[5.24, 0.04, 5.24]} />
        <meshStandardMaterial color="#111820" roughness={0.55} />
      </mesh>

      {/* Concentric synoptic isobar contour rings */}
      {[0.75, 1.35, 1.95, 2.35].map((r, idx) => (
        <mesh key={r} position={[-0.2, 0.05 + idx * 0.01, -0.15]} rotation={[Math.PI / 2, 0, 0]}>
          <torusGeometry args={[r, 0.018, 8, 72]} />
          <meshStandardMaterial color={idx === 1 ? "#1d4ed8" : "#7b8794"} roughness={0.5} />
        </mesh>
      ))}

      {/* Station towers */}
      {nodes.map(({ station, x, z, isFault, height }) => {
        const color = isFault
          ? "#c93326"
          : station.region === "coast"
            ? "#1d4ed8"
            : station.region === "hills"
              ? "#6d28d9"
              : "#157347";
        return (
          <group key={station.id} position={[x, 0.03, z]}>
            <mesh position={[0, height / 2, 0]}>
              <cylinderGeometry
                args={[isFault ? 0.09 : 0.06, isFault ? 0.12 : 0.085, height, 18]}
              />
              <meshStandardMaterial color={color} roughness={0.35} metalness={0.2} />
            </mesh>
            <mesh position={[0, height + 0.09, 0]}>
              <sphereGeometry args={[isFault ? 0.14 : 0.09, 16, 16]} />
              <meshStandardMaterial color={isFault ? "#c93326" : "#ffffff"} roughness={0.3} />
            </mesh>
            {isFault ? (
              <mesh position={[0, 0.04, 0]} rotation={[Math.PI / 2, 0, 0]}>
                <torusGeometry args={[0.38, 0.028, 10, 32]} />
                <meshStandardMaterial color="#c93326" roughness={0.4} />
              </mesh>
            ) : null}
          </group>
        );
      })}

      {/* Witness tether beams linking fault station to nearest 3 neighbours */}
      {faultNode
        ? nodes
            .filter((n) => !n.isFault)
            .sort(
              (a, b) =>
                Math.hypot(a.x - faultNode.x, a.z - faultNode.z) -
                Math.hypot(b.x - faultNode.x, b.z - faultNode.z),
            )
            .slice(0, 3)
            .map((nb) => {
              const mx = (faultNode.x + nb.x) / 2;
              const mz = (faultNode.z + nb.z) / 2;
              const len = Math.hypot(nb.x - faultNode.x, nb.z - faultNode.z);
              const angle = -Math.atan2(nb.z - faultNode.z, nb.x - faultNode.x);
              return (
                <mesh
                  key={`link-${nb.station.id}`}
                  position={[mx, 0.42, mz]}
                  rotation={[0, angle, 0]}
                >
                  <boxGeometry args={[len, 0.028, 0.028]} />
                  <meshStandardMaterial color="#6d28d9" roughness={0.3} />
                </mesh>
              );
            })
        : null}
    </group>
  );
}

function SynopticFallback({ count }: { count: number }) {
  return (
    <div className="flex h-full w-full flex-col items-center justify-center bg-surface-muted p-6 text-center">
      <svg viewBox="0 0 280 200" className="h-44 w-64" aria-hidden="true">
        <rect
          x="20"
          y="20"
          width="240"
          height="160"
          rx="10"
          fill="#F6F5F0"
          stroke="#111820"
          strokeWidth="4"
        />
        {[40, 70, 95].map((r) => (
          <ellipse
            key={r}
            cx="140"
            cy="100"
            rx={r}
            ry={r * 0.6}
            fill="none"
            stroke="#1D4ED8"
            strokeWidth="2"
          />
        ))}
        <circle cx="140" cy="84" r="8" fill="#C93326" />
        <circle cx="105" cy="112" r="6" fill="#157347" />
        <circle cx="176" cy="118" r="6" fill="#1D4ED8" />
        <line x1="140" y1="84" x2="105" y2="112" stroke="#6D28D9" strokeWidth="2.5" />
        <line x1="140" y1="84" x2="176" y2="118" stroke="#6D28D9" strokeWidth="2.5" />
      </svg>
      <p className="mt-2 text-xs font-semibold text-muted">
        {count} Indian reference stations (schematic layout)
      </p>
    </div>
  );
}

export function SynopticField3D({
  stations,
  faultStationId = "IND-DEL-MUNG",
  heightClass = "h-[360px] sm:h-[440px]",
}: {
  stations: Station[];
  faultStationId?: string;
  heightClass?: string;
}) {
  return (
    <SceneViewport
      label={`3D synoptic station relief showing ${stations.length} stations with spatial witness links`}
      heightClass={heightClass}
      cameraPosition={[0, 4.9, 5.4]}
      fov={38}
      fallback={<SynopticFallback count={stations.length} />}
    >
      {({ animate }) => (
        <SynopticFieldMesh stations={stations} faultStationId={faultStationId} animate={animate} />
      )}
    </SceneViewport>
  );
}
