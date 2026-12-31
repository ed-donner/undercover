import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { App } from "./App";

const auth = vi.hoisted(() => ({
  session: { access_token: "test-token" },
}));

function pathOf(input: RequestInfo | URL): string {
  if (typeof input === "string") return input;
  if (input instanceof URL) return input.href;
  return input.url;
}
vi.mock("@supabase/supabase-js", () => ({
  createClient: () => ({
    auth: {
      getSession: () => Promise.resolve({ data: { session: auth.session } }),
      onAuthStateChange: () => ({
        data: { subscription: { unsubscribe: () => undefined } },
      }),
      signOut: () => Promise.resolve({ error: null }),
    },
  }),
}));

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

it("shows configuration history and confirms senior settings changes", async () => {
  const settings = {
    approval_limit: 1000,
    objectives: { accuracy: 0.6, grade: 1 },
    noise: {
      accuracy: 0.1,
      grade: 0.15,
      cost_per_claim: 0.15,
      seconds_per_claim: 0.15,
    },
    tolerance: {
      accuracy: 0.1,
      grade: 0.15,
      cost_per_claim: 1,
      seconds_per_claim: 0.25,
    },
    round_spend_limit: 0.5,
    evaluation_concurrency: 25,
    changed_by: "System",
    changed_at: "2026-12-16T10:00:00Z",
    models_allowed: {
      "openai/gpt-6-luna": {
        reasoning_efforts: ["low"],
        input_price_per_million: 0.1,
        output_price_per_million: 0.5,
      },
    },
  };
  const fetchMock = vi.fn((input: RequestInfo | URL, init?: RequestInit) => {
    const path = pathOf(input);
    const data: Record<string, unknown> = {
      "/api/auth/me": { name: "Dana Whitfield", can_approve_over_limit: true },
      "/api/claims": [],
      "/api/runs/current": null,
      "/api/settings": settings,
      "/api/configuration": {
        current_version: 2,
        versions: [
          {
            version: 1,
            instructions: "Old",
            model: "Luna",
            reasoning_effort: "low",
            reason: "Seed",
            proposed_by: "System",
            approved_by: "System",
            held_out_scores: [],
            diff: "",
          },
          {
            version: 2,
            instructions: "New",
            model: "Luna",
            reasoning_effort: "low",
            reason: "Fix misses",
            proposed_by: "Dana",
            approved_by: "Dana",
            held_out_scores: [{ accuracy: 0.8, grade: 1.5 }],
            diff: "+New",
          },
        ],
      },
    };
    if (path === "/api/settings" && init?.method === "PUT")
      return Promise.resolve(new Response(JSON.stringify(settings)));
    return Promise.resolve(new Response(JSON.stringify(data[path] ?? {})));
  });
  vi.stubGlobal("fetch", fetchMock);
  render(<App />);
  fireEvent.click(await screen.findByRole("button", { name: "Configuration" }));
  expect(await screen.findByText("Current version:")).toBeDefined();
  expect(screen.getByText("+New")).toBeDefined();
  fireEvent.click(screen.getByRole("button", { name: "Settings" }));
  fireEvent.change(await screen.findByLabelText("Approval limit ($)"), {
    target: { value: "900" },
  });
  fireEvent.click(
    screen.getByRole("button", { name: "Review settings change" }),
  );
  expect(await screen.findByRole("dialog")).toBeDefined();
  fireEvent.click(screen.getByRole("button", { name: "Confirm change" }));
  await waitFor(() => {
    expect(fetchMock).toHaveBeenCalledWith(
      "/api/settings",
      expect.objectContaining({ method: "PUT" }),
    );
  });
});
