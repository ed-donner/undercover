import { defineConfig } from "@playwright/test";

// The end-to-end tests run their own backend, on a fresh copy of the seed
// data, so they never touch the database that `npm run dev` uses.
export default defineConfig({
  testDir: "e2e",
  outputDir: "e2e/test-results",
  reporter: "list",
  workers: 1,
  use: { baseURL: "http://localhost:5174" },
  webServer: [
    {
      command:
        "uv run -m backend.seed && uv run -m uvicorn backend.main:app --port 8001",
      url: "http://127.0.0.1:8001/api/health",
      reuseExistingServer: false,
      env: { UNDERCOVER_DB: "e2e/undercover-e2e.db" },
    },
    {
      command: "npx vite dashboard --port 5174 --strictPort",
      url: "http://localhost:5174",
      reuseExistingServer: false,
      env: { BACKEND_URL: "http://127.0.0.1:8001" },
    },
  ],
});
