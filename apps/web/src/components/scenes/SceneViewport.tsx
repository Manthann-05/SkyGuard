"use client";

import { Canvas } from "@react-three/fiber";
import type { ReactNode } from "react";
import { Component, useEffect, useRef, useState } from "react";

interface BoundaryProps {
  fallback: ReactNode;
  children: ReactNode;
}

interface BoundaryState {
  hasError: boolean;
}

class SceneErrorBoundary extends Component<BoundaryProps, BoundaryState> {
  state: BoundaryState = { hasError: false };

  static getDerivedStateFromError(): BoundaryState {
    return { hasError: true };
  }

  override render() {
    if (this.state.hasError) {
      return this.props.fallback;
    }
    return this.props.children;
  }
}

export interface SceneViewportProps {
  label: string;
  heightClass?: string;
  cameraPosition?: [number, number, number];
  fov?: number;
  fallback: ReactNode;
  children: (ctx: { animate: boolean }) => ReactNode;
}

/**
 * Shared resilient React Three Fiber viewport:
 * - Caps DPR at 2
 * - Pauses rendering when off-screen via IntersectionObserver
 * - Respects prefers-reduced-motion
 * - Graceful error boundary & WebGL fallback
 */
export function SceneViewport({
  label,
  heightClass = "h-[340px] sm:h-[420px]",
  cameraPosition = [4.2, 2.8, 4.8],
  fov = 36,
  fallback,
  children,
}: SceneViewportProps) {
  const hostRef = useRef<HTMLDivElement>(null);
  const [mounted, setMounted] = useState(false);
  const [visible, setVisible] = useState(true);
  const [reducedMotion, setReducedMotion] = useState(false);
  const [webglLost, setWebglLost] = useState(false);

  useEffect(() => {
    setMounted(true);
    const mq = window.matchMedia("(prefers-reduced-motion: reduce)");
    const sync = () => setReducedMotion(mq.matches);
    sync();
    mq.addEventListener("change", sync);
    return () => mq.removeEventListener("change", sync);
  }, []);

  useEffect(() => {
    const el = hostRef.current;
    if (!el || typeof IntersectionObserver === "undefined") return;
    const obs = new IntersectionObserver(([entry]) => setVisible(entry?.isIntersecting ?? true), {
      rootMargin: "120px",
    });
    obs.observe(el);
    return () => obs.disconnect();
  }, []);

  const animate = visible && !reducedMotion;

  return (
    <div
      ref={hostRef}
      role="img"
      aria-label={label}
      className={`relative w-full overflow-hidden rounded-[12px] ${heightClass}`}
    >
      {!mounted || webglLost ? (
        fallback
      ) : (
        <SceneErrorBoundary fallback={fallback}>
          <Canvas
            aria-hidden="true"
            camera={{ position: cameraPosition, fov }}
            dpr={[1, 2]}
            frameloop={animate ? "always" : "demand"}
            gl={{ antialias: true, alpha: true, powerPreference: "high-performance" }}
            fallback={fallback}
            onCreated={({ gl }) => {
              const canvas = gl.domElement;
              const onLost = (event: Event) => {
                event.preventDefault();
                setWebglLost(true);
              };
              canvas.addEventListener("webglcontextlost", onLost, false);
            }}
          >
            <ambientLight intensity={0.95} color="#ffffff" />
            <directionalLight position={[6, 8, 5]} intensity={1.35} color="#fff9ee" />
            <directionalLight position={[-5, 3, -4]} intensity={0.55} color="#dbeafe" />
            {children({ animate })}
          </Canvas>
        </SceneErrorBoundary>
      )}
    </div>
  );
}
