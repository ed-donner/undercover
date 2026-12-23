import { spawnSync } from "node:child_process";
import {
  mkdtempSync,
  rmSync,
} from "node:fs";
import os from "node:os";
import path from "node:path";
import { fileURLToPath } from "node:url";

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const temporaryRoot = path.resolve(os.tmpdir());
const temporary = mkdtempSync(path.join(temporaryRoot, "undercover-uv-cache-"));

try {
  const cache = path.join(temporary, "cache");
  const script = process.argv[2];
  if (!script) throw new Error("Pass a Python script name under scripts/");
  const result = spawnSync(
    "uv",
    ["run", "--no-sync", "python", `scripts/${script}`, ...process.argv.slice(3)],
    {
      cwd: root,
      env: { ...process.env, UV_CACHE_DIR: cache },
      stdio: "inherit",
    },
  );
  if (result.error) throw result.error;
  process.exitCode = result.status ?? 1;
} finally {
  if (path.dirname(path.resolve(temporary)) !== temporaryRoot) {
    throw new Error("Refusing to remove a temporary path outside the system temp folder");
  }
  rmSync(temporary, { recursive: true, force: true });
}
