import path from "node:path";
import { loadEnvConfig } from "@next/env";
import type { NextConfig } from "next";

// Backend and frontend share the .env file in the repository root.
loadEnvConfig(path.join(import.meta.dirname, ".."), process.env.NODE_ENV !== "production");

const config: NextConfig = {
  reactStrictMode: true,
  // Browser tests build into their own folder, next to a running development server.
  distDir: process.env.NEXT_DIST_DIR ?? ".next",
  poweredByHeader: false,
  // Addresses of 1.0. Not permanent: a browser would remember them for ever.
  redirects: async () => [
    { source: "/chat", destination: "/", permanent: false },
    { source: "/documents", destination: "/library", permanent: false },
    { source: "/playground", destination: "/lab", permanent: false },
    { source: "/evaluation", destination: "/lab/evaluation", permanent: false },
    { source: "/benchmarks", destination: "/lab/benchmarks", permanent: false },
  ],
  devIndicators: false, // would cover the theme button
  turbopack: { root: import.meta.dirname },
  env: { NEXT_PUBLIC_API_URL: process.env.NEXT_PUBLIC_API_URL ?? "http://127.0.0.1:8000" },
};

export default config;
