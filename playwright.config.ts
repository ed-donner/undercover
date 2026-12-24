import { defineConfig } from "@playwright/test";

export default defineConfig({
  testDir: "e2e",
  outputDir: "e2e/test-results",
  reporter: "list",
  use: { baseURL: "http://localhost:5173" },
  webServer: [
    {
      command: "node scripts/agent_stub.mjs",
      url: "http://127.0.0.1:8003/health",
      env: {
        UNDERCOVER_API: "http://127.0.0.1:8000",
        UNDERCOVER_API_KEY: "e2e-undercover-api-key-32-characters-long",
      },
      reuseExistingServer: false,
    },
    {
      command: "node scripts/start_e2e_backend.mjs",
      url: "http://127.0.0.1:8000/api/health",
      reuseExistingServer: true,
    },
    {
      command: "node scripts/start_e2e_dashboard.mjs",
      url: "http://localhost:5173",
      reuseExistingServer: true,
    },
  ],
});
