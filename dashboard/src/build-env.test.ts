import { mkdtempSync, rmSync, writeFileSync } from "node:fs";
import os from "node:os";
import path from "node:path";
import { describe, expect, it } from "vitest";
import { loadEnv } from "vite";

import { resolveDashboardEnvironment } from "./build-env.js";

describe("resolveDashboardEnvironment", () => {
  it("uses values loaded from .env", () => {
    const originalUrl = process.env.VITE_SUPABASE_URL;
    const originalKey = process.env.VITE_SUPABASE_PUBLISHABLE_KEY;
    const envDir = mkdtempSync(path.join(os.tmpdir(), "undercover-vite-env-"));
    try {
      delete process.env.VITE_SUPABASE_URL;
      delete process.env.VITE_SUPABASE_PUBLISHABLE_KEY;
      writeFileSync(
        path.join(envDir, ".env"),
        "VITE_SUPABASE_URL=https://from-dot-env.example\n" +
          "VITE_SUPABASE_PUBLISHABLE_KEY=public-dot-env-key\n",
      );
      expect(
        resolveDashboardEnvironment(loadEnv("production", envDir, "VITE_"), {}),
      ).toEqual({
        supabaseUrl: "https://from-dot-env.example",
        supabasePublishableKey: "public-dot-env-key",
      });
    } finally {
      if (originalUrl === undefined) delete process.env.VITE_SUPABASE_URL;
      else process.env.VITE_SUPABASE_URL = originalUrl;
      if (originalKey === undefined)
        delete process.env.VITE_SUPABASE_PUBLISHABLE_KEY;
      else process.env.VITE_SUPABASE_PUBLISHABLE_KEY = originalKey;
      if (path.dirname(path.resolve(envDir)) === path.resolve(os.tmpdir())) {
        rmSync(envDir, { recursive: true, force: true });
      }
    }
  });

  it("falls back to process environment values", () => {
    expect(
      resolveDashboardEnvironment(
        {},
        {
          VITE_SUPABASE_URL: "https://from-process.example",
          VITE_SUPABASE_PUBLISHABLE_KEY: "public-process-key",
        },
      ),
    ).toEqual({
      supabaseUrl: "https://from-process.example",
      supabasePublishableKey: "public-process-key",
    });
  });
});
