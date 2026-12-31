import { spawn } from "node:child_process";

const child = spawn(
  "npx",
  ["vite", "dashboard", "--port", "5173", "--strictPort"],
  {
    env: {
      ...process.env,
      VITE_SUPABASE_URL: "http://127.0.0.1:8003",
      VITE_SUPABASE_PUBLISHABLE_KEY: "e2e-publishable-key",
    },
    stdio: "inherit",
    shell: process.platform === "win32",
  },
);

child.on("exit", (code) => process.exit(code ?? 0));
process.on("SIGINT", () => child.kill("SIGINT"));
process.on("SIGTERM", () => child.kill("SIGTERM"));
