"use client";

import { useFrame } from "@react-three/fiber";
import { useRef } from "react";
import type { Group, Mesh } from "three";
import { SceneViewport } from "./SceneViewport";

function CoreMesh({
  ratio,
  animate,
}: {
  ratio: number; // totalError / threshold
  animate: boolean;
}) {
  const outerRef = useRef<Group>(null);
  const coreRef = useRef<Mesh>(null);
  const isFault = ratio > 1.0;

  useFrame((state, delta) => {
    if (!animate) return;
    const speed = isFault ? 1.45 : 0.42;
    if (outerRef.current) {
      outerRef.current.rotation.y += delta * speed;
      outerRef.current.rotation.x += delta * (speed * 0.45);
    }
    if (coreRef.current) {
      const s =
        1 + Math.sin(state.clock.elapsedTime * (isFault ? 5.5 : 2)) * (isFault ? 0.08 : 0.03);
      coreRef.current.scale.set(s, s, s);
    }
  });

  const color = isFault ? "#c93326" : ratio > 0.7 ? "#b45309" : "#157347";

  return (
    <group>
      <mesh ref={coreRef}>
        <icosahedronGeometry args={[0.88, 1]} />
        <meshStandardMaterial color={color} roughness={0.32} metalness={0.22} flatShading />
      </mesh>
      <group ref={outerRef}>
        <mesh rotation={[Math.PI / 3, 0, 0]}>
          <torusGeometry args={[1.38, 0.045, 12, 48]} />
          <meshStandardMaterial color="#111820" roughness={0.4} metalness={0.35} />
        </mesh>
        <mesh rotation={[0, Math.PI / 3, Math.PI / 2]}>
          <torusGeometry args={[1.62, 0.03, 12, 48]} />
          <meshStandardMaterial color="#1d4ed8" roughness={0.35} metalness={0.25} />
        </mesh>
      </group>
    </group>
  );
}

export function SignalCore3D({
  ratio,
  heightClass = "h-[240px] sm:h-[260px]",
}: {
  ratio: number;
  heightClass?: string;
}) {
  const status = ratio > 1 ? "exceeds threshold" : "within threshold";
  return (
    <SceneViewport
      label={`3D L3 reconstruction core indicating error ${status}`}
      heightClass={heightClass}
      cameraPosition={[0, 1.4, 4.4]}
      fov={38}
      fallback={
        <div className="flex h-full w-full items-center justify-center bg-surface-muted text-xs font-semibold text-muted">
          L3 ratio {ratio.toFixed(2)}× threshold
        </div>
      }
    >
      {({ animate }) => <CoreMesh ratio={ratio} animate={animate} />}
    </SceneViewport>
  );
}
