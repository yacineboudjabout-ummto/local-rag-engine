import { mkdtempSync } from "node:fs";
import { tmpdir } from "node:os";
import path from "node:path";
import { defineConfig, devices } from "@playwright/test";

/* Runs the real backend and the production build on their own ports and on an empty temporary
 * library, so a running application and its documents are never touched. */
const PORTS = { web: 3100, api: 8100, llm: 11600 };
const API = `http://127.0.0.1:${PORTS.api}`;
const WEB = `http://127.0.0.1:${PORTS.web}`;
// The config is evaluated again in every worker; the environment carries the first folder over.
const dataDir = (process.env.E2E_DATA_DIR ??= mkdtempSync(path.join(tmpdir(), "rag-e2e-")));

export default defineConfig({
  testDir: "./e2e",
  workers: 1, // all tests share one library
  forbidOnly: Boolean(process.env.CI),
  timeout: 60_000,
  expect: { timeout: 20_000 },
  reporter: process.env.CI ? "github" : "list",
  use: { baseURL: WEB, trace: "retain-on-failure", ...devices["Desktop Chrome"] },
  webServer: [
    { command: `.venv/bin/python tests/simulated_llm.py ${PORTS.llm}`, cwd: "../backend", port: PORTS.llm },
    {
      command: ".venv/bin/python -m app.main",
      cwd: "../backend",
      url: `${API}/api/health`,
      timeout: 120_000,
      env: {
        RAG_DATA_DIR: dataDir,
        RAG_PORT: String(PORTS.api),
        RAG_CORS_ORIGINS: JSON.stringify([WEB]),
        RAG_LOG_LEVEL: "WARNING",
        RAG_LLM_PROVIDER: "ollama",
        RAG_LLM_MODEL: "simulated",
        RAG_LLM_BASE_URL: `http://127.0.0.1:${PORTS.llm}`,
      },
    },
    {
      command: `npm run --silent build && npx next start --hostname 127.0.0.1 --port ${PORTS.web}`,
      url: WEB,
      timeout: 240_000,
      env: { NEXT_PUBLIC_API_URL: API, NEXT_DIST_DIR: ".next-e2e" },
    },
  ],
});
