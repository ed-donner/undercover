import { execFile, spawn } from "node:child_process";
import { access, constants, mkdtemp, rm, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { delimiter, isAbsolute, join } from "node:path";
import { promisify } from "node:util";
import { test as base } from "@playwright/test";
import { createServer } from "vite";

const exec = promisify(execFile);

async function findUv() {
  const executable = process.platform === "win32" ? "uv.exe" : "uv";
  const directories = (process.env.PATH ?? "")
    .split(delimiter)
    .filter(isAbsolute);
  for (const directory of directories) {
    const path = join(directory, executable);
    const available = await access(path, constants.X_OK).then(
      () => true,
      () => false,
    );
    if (available) return path;
  }
  throw new Error("The browser tests require uv on PATH.");
}

function stopWhenClosed(child: ReturnType<typeof spawn>) {
  return new Promise<void>((resolve) => {
    child.once("close", () => {
      resolve();
    });
  });
}

async function startBackend(uv: string, path: string, port = 0) {
  const child = spawn(
    uv,
    ["run", "--no-sync", "-m", "backend.tests.browser_server", String(port)],
    {
      env: { ...process.env, UNDERCOVER_DB: path },
      stdio: ["pipe", "ignore", "pipe"],
      windowsHide: true,
    },
  );
  const closed = stopWhenClosed(child);
  const stop = async () => {
    child.stdin.end();
    await closed;
  };

  let output = "";
  try {
    const origin = await new Promise<string>((resolve, reject) => {
      const timeout = setTimeout(() => {
        reject(new Error(`Backend startup timed out.\n${output}`));
      }, 15_000);
      child.once("error", (error) => {
        clearTimeout(timeout);
        reject(error);
      });
      child.once("exit", (code) => {
        clearTimeout(timeout);
        reject(
          new Error(`Backend exited with code ${String(code)}.\n${output}`),
        );
      });
      child.stderr.setEncoding("utf8").on("data", (chunk: string) => {
        output += chunk;
        const url = /Uvicorn running on (http:\/\/127\.0\.0\.1:\d+)/.exec(
          output,
        )?.[1];
        if (url) {
          clearTimeout(timeout);
          resolve(url);
        }
      });
    });
    return { origin, stop };
  } catch (error) {
    await stop();
    throw error;
  }
}

interface Pilot {
  origin: string;
  run: (claimId: string, gate?: string) => Promise<void>;
  restart: () => Promise<void>;
  gate: () => { path: string; release: () => Promise<void> };
}

export const test = base.extend<{ pilot: Pilot }>({
  pilot: async ({ browserName }, use) => {
    const uv = await findUv();
    const directory = await mkdtemp(
      join(tmpdir(), `undercover-${browserName}-`),
    );
    const path = join(directory, "pilot.sqlite3");
    let backend = await startBackend(uv, path);
    try {
      const vite = await createServer({
        root: "dashboard",
        server: {
          host: "127.0.0.1",
          proxy: { "/api": backend.origin },
        },
      });
      try {
        await vite.listen(0);
        const address = vite.httpServer?.address();
        if (!address || typeof address === "string")
          throw new Error("Vite did not bind a port");
        await use({
          origin: `http://127.0.0.1:${String(address.port)}`,
          run: async (claimId, gate) => {
            const args = [
              "run",
              "--no-sync",
              "-m",
              "agent.tests.browser_agent",
              claimId,
            ];
            if (gate) args.push("--gate", gate);
            await exec(uv, args, {
              env: { ...process.env, UNDERCOVER_API: backend.origin },
              timeout: 35_000,
              windowsHide: true,
            });
          },
          restart: async () => {
            const port = Number(new URL(backend.origin).port);
            await backend.stop();
            backend = await startBackend(uv, path, port);
          },
          gate: () => {
            const path = join(directory, "allow-decision");
            return { path, release: () => writeFile(path, "") };
          },
        });
      } finally {
        await vite.close();
      }
    } finally {
      await backend.stop();
      await rm(directory, { recursive: true, force: true });
    }
  },
  baseURL: async ({ pilot }, use) => {
    await use(pilot.origin);
  },
});
