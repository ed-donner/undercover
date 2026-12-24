import { spawn } from "node:child_process";

const backendHealth = "http://127.0.0.1:8000/api/health";

while (true) {
  try {
    const response = await fetch(backendHealth);
    if (response.ok) break;
  } catch {
    // The backend may still be loading its persisted Supabase records.
  }
  await new Promise((resolve) => setTimeout(resolve, 1000));
}

const agent = spawn("uv", ["run", "--env-file", ".env", "-m", "runtime.main"], {
  stdio: "inherit",
  shell: process.platform === "win32",
});

agent.on("exit", (code) => process.exit(code ?? 0));
process.on("SIGINT", () => agent.kill("SIGINT"));
process.on("SIGTERM", () => agent.kill("SIGTERM"));
