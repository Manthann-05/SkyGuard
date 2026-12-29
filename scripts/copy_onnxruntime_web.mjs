import { copyFile, mkdir } from "node:fs/promises";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const repoRoot = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const runtimeDist = resolve(repoRoot, "apps", "web", "node_modules", "onnxruntime-web", "dist");
const publicRuntime = resolve(repoRoot, "apps", "web", "public", "onnxruntime");
const files = ["ort-wasm-simd-threaded.mjs", "ort-wasm-simd-threaded.wasm"];

await mkdir(publicRuntime, { recursive: true });
await Promise.all(
  files.map((name) => copyFile(resolve(runtimeDist, name), resolve(publicRuntime, name))),
);
