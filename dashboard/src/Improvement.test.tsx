import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { Improvement } from "./Improvement";

const api = vi.hoisted(() => ({ request: vi.fn() }));
vi.mock("./auth", () => ({ apiRequest: api.request }));

const handler = {
  handler_id: "HND-01",
  name: "Dana Whitfield",
  email: "dana.whitfield@undercover.example",
  can_approve_over_limit: true,
};

afterEach(() => {
  cleanup();
  vi.clearAllMocks();
});

it("starts a round only after confirmation and shows the active proposal", async () => {
  let round: Record<string, unknown> | null = null;
  api.request.mockImplementation((path: string) => {
    if (path === "/api/improvements")
      return Promise.resolve(round ? [round] : []);
    if (path === "/api/configuration/current")
      return Promise.resolve({
        version: 1,
        instructions: "Check policy wording.",
        model: "openai/gpt-6-luna",
        reasoning_effort: "low",
      });
    if (path === "/api/recipes")
      return Promise.resolve({ current_version: 1, versions: [] });
    if (path === "/api/improvements/start") {
      round = {
        round_id: "round-1",
        status: "awaiting_approval",
        stage: "proposal",
        created_at: "2026-12-16T10:00:00Z",
        started_by: "Dana Whitfield",
        configuration_version: 1,
        recipe_version: 1,
        proposal: {
          type: "propose_change",
          model: "openai/gpt-6-luna",
          reasoning_effort: "low",
          instructions: "Check every policy clause.",
          reason: "Reduce missed exclusions.",
        },
      };
      return Promise.resolve({ round_id: "round-1" });
    }
    return Promise.resolve({});
  });

  render(<Improvement handler={handler} />);
  fireEvent.click(
    await screen.findByRole("button", { name: "Start improvement round" }),
  );
  expect(await screen.findByRole("dialog")).toBeDefined();
  fireEvent.click(screen.getByRole("button", { name: "Confirm" }));
  expect(await screen.findByText("HANDLER REVIEW REQUIRED")).toBeDefined();
  expect(screen.getByText("openai/gpt-6-luna")).toBeDefined();
  expect(screen.getByText("-Check policy wording.")).toBeDefined();
  expect(screen.getByText("+Check every policy clause.")).toBeDefined();
  expect(api.request).toHaveBeenCalledWith("/api/improvements/start", {
    method: "POST",
  });
});

it("requires a reason and confirmation before rejecting a proposal", async () => {
  const round = {
    round_id: "round-2",
    status: "awaiting_approval",
    stage: "proposal",
    created_at: "2026-12-16T10:00:00Z",
    started_by: "Dana Whitfield",
    configuration_version: 1,
    recipe_version: 1,
    proposal: {
      type: "propose_change",
      model: "openai/gpt-6-luna",
      reasoning_effort: "low",
      instructions: "Check every policy clause.",
      reason: "Reduce missed exclusions.",
    },
  };
  api.request.mockImplementation((path: string) => {
    if (path === "/api/improvements") return Promise.resolve([round]);
    if (path === "/api/configuration/current")
      return Promise.resolve({
        version: 1,
        instructions: "Check policy wording.",
        model: "openai/gpt-6-luna",
        reasoning_effort: "low",
      });
    if (path === "/api/recipes")
      return Promise.resolve({ current_version: 1, versions: [] });
    return Promise.resolve({ status: "working" });
  });

  render(<Improvement handler={handler} />);
  fireEvent.click(
    await screen.findByRole("button", { name: "Review rejection" }),
  );
  const confirm = await screen.findByRole("button", { name: "Confirm" });
  expect(confirm).toHaveProperty("disabled", true);
  fireEvent.change(screen.getByLabelText("Reason for rejection"), {
    target: { value: "Keep the current policy detail." },
  });
  fireEvent.click(confirm);
  await waitFor(() => {
    expect(api.request).toHaveBeenCalledWith(
      "/api/improvements/round-2/decision",
      {
        method: "POST",
        body: JSON.stringify({
          decision: "reject",
          reason: "Keep the current policy detail.",
        }),
      },
    );
  });
});

it("explains senior permissions and keeps the empty state actionable", async () => {
  api.request.mockImplementation((path: string) => {
    if (path === "/api/improvements") return Promise.resolve([]);
    if (path === "/api/configuration/current")
      return Promise.resolve({
        version: 1,
        instructions: "Check policy wording.",
        model: "openai/gpt-6-luna",
        reasoning_effort: "low",
      });
    return Promise.resolve({ current_version: 1, versions: [] });
  });
  render(
    <Improvement handler={{ ...handler, can_approve_over_limit: false }} />,
  );
  expect(await screen.findByText("No improvement rounds yet")).toBeDefined();
  expect(
    screen.getByText(/Only a senior handler can start or stop rounds/),
  ).toBeDefined();
  expect(
    screen.queryByRole("button", { name: "Start improvement round" }),
  ).toBeNull();
});

it("shows verdict measures, review history, recipe diffs and previous rounds", async () => {
  const latest = {
    round_id: "round-latest",
    status: "complete",
    stage: "complete",
    created_at: "2026-12-16T10:00:00Z",
    started_by: "Dana Whitfield",
    configuration_version: 1,
    recipe_version: 1,
    tried_version: 2,
    verdict_reached: true,
    kept: false,
    reason: "The candidate missed the accuracy objective.",
    cost: 0.1234,
    held_out_before: {
      accuracy: 0.8,
      grade: 1.5,
      cost_per_claim: 0.02,
      seconds_per_claim: 12,
    },
    held_out_after: {
      accuracy: 0.7,
      grade: 1.2,
      cost_per_claim: 0.03,
      seconds_per_claim: 14,
    },
    history: [
      {
        type: "reject",
        reason: "Add the policy reference.",
        handler: "Dana Whitfield",
      },
      { type: "approve", reason: "Ready to test.", handler: "Dana Whitfield" },
      {
        type: "stopped",
        reason: "Not needed after verdict.",
        handler: "Dana Whitfield",
      },
    ],
  };
  const previous = {
    ...latest,
    round_id: "round-previous",
    status: "stopped",
    verdict_reached: false,
  };
  api.request.mockImplementation((path: string) => {
    if (path === "/api/improvements")
      return Promise.resolve([latest, previous]);
    if (path === "/api/configuration/current")
      return Promise.resolve({
        version: 1,
        instructions: "Check policy wording.",
        model: "openai/gpt-6-luna",
        reasoning_effort: "low",
      });
    if (path === "/api/recipes")
      return Promise.resolve({
        current_version: 2,
        versions: [
          {
            version: 1,
            recipe: "Read results and improve.",
            reason: "Initial version.",
            approved_by: "System",
            diff: "--- recipe-v0\n+++ recipe-v1\n+Read results and improve.",
          },
          {
            version: 2,
            recipe: "Read results.\nUse read_results.",
            reason: "Clarify the evaluation step.",
            approved_by: "Dana Whitfield",
            diff: "@@ -1 +1,2 @@\n-Read results and improve.\n+Read results.\n+Use read_results.",
          },
        ],
      });
    return Promise.resolve({});
  });

  render(<Improvement handler={handler} />);
  expect(await screen.findByText("Version 2 rolled back")).toBeDefined();
  expect(screen.getAllByText("$0.1234")).toHaveLength(2);
  expect(screen.getByText("Add the policy reference.")).toBeDefined();
  expect(screen.getByText("Ready to test.")).toBeDefined();
  expect(screen.getByText("Not needed after verdict.")).toBeDefined();
  expect(
    screen.getByRole("img", { name: /Held-out accuracy and grade/ }),
  ).toBeDefined();
  expect(
    screen.getByRole("heading", { name: "Previous rounds" }),
  ).toBeDefined();
  expect(screen.getByText("v1 → v2")).toBeDefined();
  expect(
    screen.getByText(
      "Clarify the evaluation step. · approved by Dana Whitfield",
    ),
  ).toBeDefined();

  fireEvent.change(screen.getByLabelText("Version"), {
    target: { value: "1" },
  });
  expect(
    screen.getByText("Initial version. · approved by System"),
  ).toBeDefined();
  expect(screen.getByText("+Read results and improve.")).toBeDefined();
});
