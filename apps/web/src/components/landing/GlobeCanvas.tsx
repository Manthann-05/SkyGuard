"use client";

import { Canvas, useFrame } from "@react-three/fiber";
import { useEffect, useMemo, useRef, useState } from "react";
import type { Group, Vector3Tuple } from "three";
import type { Station } from "@/lib/api";
import { StationGlobeFallback } from "./StationGlobeFallback";

function stationPosition(station: Station, radius: number): Vector3Tuple {
  const latitude = (station.lat * Math.PI) / 180;
  const longitude = (station.lon * Math.PI) / 180;
  return [
    -radius * Math.cos(latitude) * Math.cos(longitude),
    radius * Math.sin(latitude),
    radius * Math.cos(latitude) * Math.sin(longitude),
  ];
}

function Globe({ stations, animate }: { stations: Station[]; animate: boolean }) {
  const group = useRef<Group>(null);

  useFrame((_state, delta) => {
    if (animate && group.current) group.current.rotation.y += delta * 0.045;
  });

  const markers = useMemo(
    () => stations.map((station) => ({ station, position: stationPosition(station, 1.025) })),
    [stations],
  );

  return (
    <group ref={group} rotation={[0.2, -0.5, 0.08]}>
      <mesh>
        <sphereGeometry args={[1, 48, 32]} />
        <meshBasicMaterial color="#E9EEF0" />
      </mesh>
      <mesh>
        <sphereGeometry args={[1.006, 24, 16]} />
        <meshBasicMaterial color="#1F5AA6" wireframe transparent opacity={0.72} />
      </mesh>
      <mesh rotation={[Math.PI / 2, 0, 0]}>
        <torusGeometry args={[1.08, 0.004, 6, 96]} />
        <meshBasicMaterial color="#0E2233" transparent opacity={0.65} />
      </mesh>
      {markers.map(({ station, position }) => (
        <mesh key={station.id} position={position}>
          <sphereGeometry args={[0.024, 10, 10]} />
          <meshBasicMaterial color="#1F5AA6" />
        </mesh>
      ))}
    </group>
  );
}

export function GlobeCanvas({ stations }: { stations: Station[] }) {
  const [visible, setVisible] = useState(false);
  const [reducedMotion, setReducedMotion] = useState(true);
  const host = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const target = host.current;
    if (!target) return;
    const observer = new IntersectionObserver(
      ([entry]) => setVisible(entry?.isIntersecting ?? false),
      { rootMargin: "120px" },
    );
    observer.observe(target);
    return () => observer.disconnect();
  }, []);

  useEffect(() => {
    const query = window.matchMedia("(prefers-reduced-motion: reduce)");
    const update = () => setReducedMotion(query.matches);
    update();
    query.addEventListener("change", update);
    return () => query.removeEventListener("change", update);
  }, []);

  const fallbackLabel = `${stations.length} markers from the station API. The schematic globe is not a map.`;

  return (
    <div ref={host} className="min-h-[300px] sm:min-h-[420px]">
      <Canvas
        aria-hidden="true"
        camera={{ position: [0, 0, 3.45], fov: 36 }}
        dpr={[1, 2]}
        fallback={<StationGlobeFallback stations={stations} label={fallbackLabel} />}
        frameloop={visible && !reducedMotion ? "always" : "demand"}
        gl={{ alpha: true, antialias: true, powerPreference: "low-power" }}
      >
        <ambientLight intensity={1.6} />
        <Globe stations={stations} animate={visible && !reducedMotion} />
      </Canvas>
    </div>
  );
}
