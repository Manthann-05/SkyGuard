"use client";

import { useFrame } from "@react-three/fiber";
import { useEffect, useMemo, useRef } from "react";
import type { Group, InstancedMesh } from "three";
import { Object3D } from "three";
import { SceneViewport } from "./SceneViewport";

const SLAT_COUNT_PER_SIDE = 6;

function LouvredWall({
  position,
  rotationY,
}: {
  position: [number, number, number];
  rotationY: number;
}) {
  const meshRef = useRef<InstancedMesh>(null);
  const dummy = useMemo(() => new Object3D(), []);

  useEffect(() => {
    const mesh = meshRef.current;
    if (!mesh) return;
    for (let i = 0; i < SLAT_COUNT_PER_SIDE; i += 1) {
      dummy.position.set(0, -0.58 + i * 0.23, 0);
      dummy.rotation.set(0.42, 0, 0);
      dummy.scale.set(1, 1, 1);
      dummy.updateMatrix();
      mesh.setMatrixAt(i, dummy.matrix);
    }
    mesh.instanceMatrix.needsUpdate = true;
  }, [dummy]);

  return (
    <group position={position} rotation={[0, rotationY, 0]}>
      <instancedMesh ref={meshRef} args={[undefined, undefined, SLAT_COUNT_PER_SIDE]}>
        <boxGeometry args={[1.48, 0.08, 0.2]} />
        <meshStandardMaterial color="#fbfaf6" roughness={0.55} metalness={0.05} />
      </instancedMesh>
      {/* Corner frame posts */}
      <mesh position={[-0.78, 0, 0]}>
        <boxGeometry args={[0.1, 1.48, 0.14]} />
        <meshStandardMaterial color="#111820" roughness={0.45} metalness={0.15} />
      </mesh>
      <mesh position={[0.78, 0, 0]}>
        <boxGeometry args={[0.1, 1.48, 0.14]} />
        <meshStandardMaterial color="#111820" roughness={0.45} metalness={0.15} />
      </mesh>
    </group>
  );
}

function StevensonMesh({ exploded, animate }: { exploded: number; animate: boolean }) {
  const rootRef = useRef<Group>(null);
  const roofRef = useRef<Group>(null);
  const sensorsRef = useRef<Group>(null);

  useFrame((state, delta) => {
    if (!animate) return;
    if (rootRef.current) {
      rootRef.current.rotation.y += delta * 0.28;
    }
    const pulse = Math.sin(state.clock.elapsedTime * 1.8) * 0.04;
    if (roofRef.current) {
      roofRef.current.position.y = 1.1 + exploded * 0.95 + pulse;
    }
    if (sensorsRef.current) {
      sensorsRef.current.position.y = 0.25 + exploded * 0.35 + pulse * 0.5;
    }
  });

  const wallOffset = 0.8 + exploded * 0.62;
  const baseDrop = -0.95 - exploded * 0.4;

  return (
    <group ref={rootRef} position={[0, -0.35, 0]} rotation={[0.08, -0.55, 0]}>
      {/* Drafting plinth base */}
      <mesh position={[0, -1.65, 0]}>
        <cylinderGeometry args={[1.95, 2.08, 0.14, 48]} />
        <meshStandardMaterial color="#dedcd2" roughness={0.8} metalness={0.05} />
      </mesh>
      <mesh position={[0, -1.56, 0]} rotation={[Math.PI / 2, 0, 0]}>
        <torusGeometry args={[1.95, 0.025, 10, 64]} />
        <meshStandardMaterial color="#111820" roughness={0.5} />
      </mesh>

      {/* Four support legs */}
      {(
        [
          [-0.68, -1.18, -0.68],
          [0.68, -1.18, -0.68],
          [-0.68, -1.18, 0.68],
          [0.68, -1.18, 0.68],
        ] as [number, number, number][]
      ).map(([x, y, z], i) => (
        <mesh key={i} position={[x, y + baseDrop * 0.2, z]}>
          <boxGeometry args={[0.11, 0.86, 0.11]} />
          <meshStandardMaterial color="#111820" roughness={0.45} metalness={0.2} />
        </mesh>
      ))}

      {/* Floor plate */}
      <mesh position={[0, baseDrop + 0.18, 0]}>
        <boxGeometry args={[1.68, 0.12, 1.68]} />
        <meshStandardMaterial color="#f6f5f0" roughness={0.6} />
      </mesh>

      {/* Four instanced louvred sides */}
      <LouvredWall position={[0, 0.15, wallOffset]} rotationY={0} />
      <LouvredWall position={[0, 0.15, -wallOffset]} rotationY={Math.PI} />
      <LouvredWall position={[wallOffset, 0.15, 0]} rotationY={Math.PI / 2} />
      <LouvredWall position={[-wallOffset, 0.15, 0]} rotationY={-Math.PI / 2} />

      {/* Internal T / P / RH sensor trio */}
      <group ref={sensorsRef} position={[0, 0.25 + exploded * 0.35, 0]}>
        {/* Temperature probe (Vermilion) */}
        <group position={[-0.38 - exploded * 0.28, 0, 0]}>
          <mesh position={[0, 0.05, 0]}>
            <cylinderGeometry args={[0.075, 0.075, 0.92, 20]} />
            <meshStandardMaterial color="#c93326" roughness={0.35} metalness={0.25} />
          </mesh>
          <mesh position={[0, -0.44, 0]}>
            <sphereGeometry args={[0.13, 20, 20]} />
            <meshStandardMaterial color="#c93326" roughness={0.3} metalness={0.3} />
          </mesh>
        </group>

        {/* Pressure barometer drum (Cobalt) */}
        <group position={[0, 0.05, 0]}>
          <mesh>
            <cylinderGeometry args={[0.24, 0.24, 0.54, 24]} />
            <meshStandardMaterial color="#1d4ed8" roughness={0.35} metalness={0.35} />
          </mesh>
          <mesh position={[0, 0.3, 0]}>
            <torusGeometry args={[0.16, 0.035, 10, 24]} />
            <meshStandardMaterial color="#111820" roughness={0.4} metalness={0.4} />
          </mesh>
        </group>

        {/* Relative Humidity capsule (Pine / Clear) */}
        <group position={[0.38 + exploded * 0.28, 0.05, 0]}>
          <mesh>
            <capsuleGeometry args={[0.11, 0.52, 10, 20]} />
            <meshStandardMaterial color="#157347" roughness={0.35} metalness={0.2} />
          </mesh>
          <mesh position={[0, 0.24, 0]} rotation={[Math.PI / 2, 0, 0]}>
            <torusGeometry args={[0.13, 0.025, 10, 24]} />
            <meshStandardMaterial color="#ffffff" roughness={0.3} />
          </mesh>
        </group>
      </group>

      {/* Double ventilated roof cap */}
      <group ref={roofRef} position={[0, 1.1 + exploded * 0.95, 0]}>
        <mesh position={[0, -0.05, 0]}>
          <boxGeometry args={[1.86, 0.1, 1.86]} />
          <meshStandardMaterial color="#ffffff" roughness={0.5} />
        </mesh>
        <mesh position={[0, 0.12, 0]}>
          <boxGeometry args={[2.08, 0.12, 2.08]} />
          <meshStandardMaterial color="#111820" roughness={0.45} metalness={0.18} />
        </mesh>
        <mesh position={[0, 0.26, 0]}>
          <boxGeometry args={[1.2, 0.08, 1.2]} />
          <meshStandardMaterial color="#1d4ed8" roughness={0.35} metalness={0.25} />
        </mesh>
      </group>
    </group>
  );
}

function StevensonFallback() {
  return (
    <div className="flex h-full w-full items-center justify-center bg-surface-muted p-6">
      <svg viewBox="0 0 240 240" className="h-56 w-56" aria-hidden="true">
        <rect x="44" y="42" width="152" height="16" rx="3" fill="#111820" />
        <rect
          x="58"
          y="66"
          width="124"
          height="98"
          rx="4"
          fill="#FFFFFF"
          stroke="#111820"
          strokeWidth="4"
        />
        {[82, 102, 122, 142].map((y) => (
          <line key={y} x1="68" y1={y} x2="172" y2={y} stroke="#111820" strokeWidth="4" />
        ))}
        <circle cx="96" cy="115" r="10" fill="#C93326" />
        <rect x="114" y="99" width="14" height="32" rx="4" fill="#1D4ED8" />
        <circle cx="146" cy="115" r="10" fill="#157347" />
        <rect x="74" y="164" width="10" height="44" fill="#111820" />
        <rect x="156" y="164" width="10" height="44" fill="#111820" />
      </svg>
    </div>
  );
}

export function StevensonScreen3D({
  exploded = 0,
  heightClass = "h-[360px] sm:h-[460px]",
}: {
  exploded?: number;
  heightClass?: string;
}) {
  return (
    <SceneViewport
      label="Interactive 3D Stevenson screen housing temperature, pressure, and humidity sensors"
      heightClass={heightClass}
      cameraPosition={[4.3, 2.3, 4.9]}
      fov={35}
      fallback={<StevensonFallback />}
    >
      {({ animate }) => <StevensonMesh exploded={exploded} animate={animate} />}
    </SceneViewport>
  );
}
