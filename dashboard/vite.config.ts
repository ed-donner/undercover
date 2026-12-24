import react from "@vitejs/plugin-react";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { loadEnv } from "vite";
import { defineConfig } from "vitest/config";

import { resolveDashboardEnvironment } from "./src/build-env.js";

export default defineConfig(({ mode }) => {
  const configDir = dirname(fileURLToPath(import.meta.url));
  const envDir = mode === "test" ? undefined : resolve(configDir, "..");
  const dashboardEnv = resolveDashboardEnvironment(
    envDir ? loadEnv(mode, envDir, "VITE_") : {},
    process.env,
  );
  return {
    envDir,
    define: {
      "import.meta.env.VITE_SUPABASE_URL": JSON.stringify(
        dashboardEnv.supabaseUrl,
      ),
      "import.meta.env.VITE_SUPABASE_PUBLISHABLE_KEY": JSON.stringify(
        dashboardEnv.supabasePublishableKey,
      ),
    },
    build: { outDir: "dist", emptyOutDir: true },
    plugins: [react()],
    server: { proxy: { "/api": "http://127.0.0.1:8000" } },
    test: {
      environment: "jsdom",
      coverage: {
        include: ["src/**"],
        exclude: ["src/main.tsx"],
        thresholds: { statements: 80 },
      },
    },
  };
});
