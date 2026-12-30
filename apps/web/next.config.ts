import type { NextConfig } from "next";

const useStandalone =
  process.env.NEXT_OUTPUT_STANDALONE === "true" ||
  (process.platform !== "win32" && !process.env.VERCEL);

const nextConfig: NextConfig = {
  reactStrictMode: true,
  ...(useStandalone ? { output: "standalone" as const } : {}),
};

export default nextConfig;
