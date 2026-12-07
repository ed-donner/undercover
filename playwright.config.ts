import { rmSync } from "node:fs";
import { defineConfig } from "@playwright/test";

// The tests run their own backend on a fresh database, apart from `npm run dev`.
const database = "e2e/test-results/e2e.db";
rmSync(database, { force: true });

export default defineConfig({
  testDir: "e2e",
  outputDir: "e2e/test-results",
  reporter: "list",
  workers: 1,
  use: { baseURL: "http://localhost:5174" },
  webServer: [
    {
      command: "uv run -m uvicorn backend.main:app --port 8100",
      url: "http://127.0.0.1:8100/api/health",
      env: { UNDERCOVER_DB: database },
    },
    {
      command: "npx vite dashboard --port 5174 --strictPort",
      url: "http://localhost:5174",
      env: { BACKEND_URL: "http://127.0.0.1:8100" },
    },
  ],
});
