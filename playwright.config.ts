import { defineConfig } from "@playwright/test";
import { tmpdir } from "node:os";
import { join } from "node:path";

// The end-to-end run has its own ports and its own database, so it never
// touches a development server or the development data.
const BACKEND_PORT = "8100";
const DASHBOARD_PORT = "5180";
const DATABASE = join(tmpdir(), "undercover-e2e.db");

export default defineConfig({
  testDir: "e2e",
  outputDir: "e2e/test-results",
  reporter: "list",
  use: { baseURL: `http://localhost:${DASHBOARD_PORT}` },
  webServer: [
    {
      command: `uv run -m backend.seed && uv run -m uvicorn backend.main:app --port ${BACKEND_PORT}`,
      env: { UNDERCOVER_DB: DATABASE },
      url: `http://127.0.0.1:${BACKEND_PORT}/api/health`,
      reuseExistingServer: false,
      timeout: 120_000,
    },
    {
      command: `npx vite dashboard --port ${DASHBOARD_PORT} --strictPort`,
      env: { BACKEND_URL: `http://127.0.0.1:${BACKEND_PORT}` },
      url: `http://localhost:${DASHBOARD_PORT}`,
      reuseExistingServer: false,
    },
  ],
});
