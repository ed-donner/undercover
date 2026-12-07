import { defineConfig } from "@playwright/test";

const BACKEND_PORT = 8001;
const DASHBOARD_PORT = 5174;

export default defineConfig({
  testDir: "e2e",
  outputDir: "e2e/test-results",
  reporter: "list",
  workers: 1,
  use: { baseURL: `http://localhost:${String(DASHBOARD_PORT)}` },
  webServer: [
    {
      command: `uv run -m backend.seed && uv run -m uvicorn backend.main:app --port ${String(BACKEND_PORT)}`,
      url: `http://127.0.0.1:${String(BACKEND_PORT)}/api/health`,
      env: { UNDERCOVER_DB: "e2e/e2e.db" },
      reuseExistingServer: false,
    },
    {
      command: `npx vite dashboard --port ${String(DASHBOARD_PORT)} --strictPort --bypass-lock`,
      url: `http://localhost:${String(DASHBOARD_PORT)}`,
      env: { BACKEND_URL: `http://127.0.0.1:${String(BACKEND_PORT)}` },
      reuseExistingServer: false,
    },
  ],
});
