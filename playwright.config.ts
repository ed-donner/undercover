import { mkdtempSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { defineConfig } from "@playwright/test";

const database = join(
  mkdtempSync(join(tmpdir(), "undercover-e2e-")),
  "claims.sqlite3",
);

export default defineConfig({
  testDir: "e2e",
  outputDir: "e2e/test-results",
  reporter: "list",
  workers: 1,
  use: { baseURL: "http://127.0.0.1:5174" },
  webServer: [
    {
      command:
        "uv run -m uvicorn backend.tests.dashboard_app:app --host 127.0.0.1 --port 8001",
      url: "http://127.0.0.1:8001/api/health",
      env: {
        DATABASE_PATH: database,
        BACKEND_URL: "http://127.0.0.1:8001",
        OPENROUTER_API_KEY: "stub-only",
      },
      reuseExistingServer: false,
    },
    {
      command: "npx vite dashboard --host 127.0.0.1 --port 5174 --strictPort",
      url: "http://127.0.0.1:5174",
      env: { BACKEND_PROXY: "http://127.0.0.1:8001" },
      reuseExistingServer: false,
    },
  ],
});
