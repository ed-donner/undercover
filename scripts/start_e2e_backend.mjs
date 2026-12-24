import { spawn } from "node:child_process";

const environment = {
  ...process.env,
  UNDERCOVER_AGENT: "http://127.0.0.1:8003",
  UNDERCOVER_API: "http://127.0.0.1:8000",
  UNDERCOVER_API_KEY: "e2e-undercover-api-key-32-characters-long",
  UNDERCOVER_AGENT_RUNTIME: "",
  VITE_SUPABASE_URL: "http://127.0.0.1:8003",
  VITE_SUPABASE_PUBLISHABLE_KEY: "e2e-publishable-key",
};

const seed = spawn("uv", ["run", "python", "scripts/seed_e2e.py"], {
  env: environment,
  stdio: "inherit",
  shell: process.platform === "win32",
});

seed.on("exit", (seedCode) => {
  if (seedCode !== 0) process.exit(seedCode ?? 1);
  startBackend();
});

function startBackend() {
  const child = spawn(
    "uv",
    [
      "run",
      "-m",
      "uvicorn",
      "backend.main:app",
      "--host",
      "127.0.0.1",
      "--port",
      "8000",
    ],
    {
      env: environment,
      stdio: "inherit",
      shell: process.platform === "win32",
    },
  );

  child.on("exit", (code) => process.exit(code ?? 0));
  process.on("SIGINT", () => child.kill("SIGINT"));
  process.on("SIGTERM", () => child.kill("SIGTERM"));
}
