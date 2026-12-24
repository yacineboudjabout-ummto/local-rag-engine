import path from "node:path";
import { loadEnvConfig } from "@next/env";
import type { NextConfig } from "next";

// Backend and frontend share the .env file in the repository root.
loadEnvConfig(path.join(import.meta.dirname, ".."), process.env.NODE_ENV !== "production");

const config: NextConfig = {
  reactStrictMode: true,
  poweredByHeader: false,
  devIndicators: false, // would cover the theme button
  turbopack: { root: import.meta.dirname },
  env: { NEXT_PUBLIC_API_URL: process.env.NEXT_PUBLIC_API_URL ?? "http://127.0.0.1:8000" },
};

export default config;
