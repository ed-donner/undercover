import {
  cleanup,
  act,
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { App } from "./App";

const authState = vi.hoisted(() => ({
  session: null as { access_token: string } | null,
  signInError: false,
}));

vi.mock("@supabase/supabase-js", () => ({
  createClient: () => ({
    auth: {
      getSession: () =>
        Promise.resolve({ data: { session: authState.session } }),
      onAuthStateChange: () => ({
        data: { subscription: { unsubscribe: () => undefined } },
      }),
      signInWithPassword: () => {
        if (!authState.signInError)
          authState.session = { access_token: "test-token" };
        return Promise.resolve({
          error: authState.signInError ? new Error("Denied") : null,
        });
      },
      signOut: () => {
        authState.session = null;
        return Promise.resolve({ error: null });
      },
    },
  }),
}));

const claim = (status = "waiting") => ({
  claim_id: "CLM-1001",
  summary: "Delayed flight",
  status,
  amount_claimed: 1200,
  story: "The flight was delayed.",
  items: [{ description: "Hotel", amount: 1200 }],
  documents: [{ name: "Hotel receipt", content: "Paid $1,200" }],
  activity: [
    {
      kind: "status",
      name: "UnderCover",
      message: "Claim received.",
      details: {},
      sources: [],
    },
    {
      kind: "lookup",
      name: "read_section",
      message: "Claims manual section 4.",
      details: {},
      sources: [
        {
          file: "claims_manual.md",
          system: "Claims operations",
          owner: "Claims Operations",
          reviewed: "2026-08-01",
        },
      ],
    },
    {
      kind: "lookup",
      name: "read_section",
      message: "Claims manual section 4.",
      details: {},
      sources: [
        {
          file: "claims_manual.md",
          system: "Claims operations",
          owner: "Claims Operations",
          reviewed: "2026-08-01",
        },
      ],
    },
  ],
  evidence_read: [],
  decision:
    status === "waiting_for_signoff" || status === "decided"
      ? {
          decision: "approve",
          payout: 1200,
          reason: "Section 3 covers the delay. Receipts support the costs.",
          section: "Policy wording section 3",
          decided_by: "UnderCover Agent, configuration v1",
          decided_at: "2026-08-28T10:00:00+00:00",
          manual_version: "2026.2",
          calculation: [
            { step: "Hotel and meals", amount: 1350 },
            { step: "Less the deductible", amount: -150 },
          ],
        }
      : null,
  signed_off: status === "decided",
  paid_amount: null,
  policy: {
    plan: "premium",
    purchased_on: "2026-04-22",
    travelers: ["Maya Patel"],
    add_ons: [],
    trip: {
      destination: "Rome, Italy",
      departs_on: "2026-06-10",
      returns_on: "2026-06-18",
      trip_cost: 3100,
    },
  },
  customer: {
    name: "Maya Patel",
    previous_claims: [
      {
        claim_id: "CLM-0412",
        filed_on: "2024-08-19",
        summary: "Checked bag arrived late",
        outcome: "approved",
        amount_paid: 140,
      },
    ],
  },
  policy_wording: "Section 3",
});

function pathOf(input: RequestInfo | URL): string {
  if (typeof input === "string") return input;
  if (input instanceof URL) return input.href;
  return input.url;
}

afterEach(() => {
  authState.session = { access_token: "test-token" };
  authState.signInError = false;
  cleanup();
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

it("requires handler credentials and signs in through Supabase", async () => {
  authState.session = null;
  authState.signInError = true;
  vi.stubGlobal(
    "fetch",
    vi.fn((input: RequestInfo | URL) => {
      const path = pathOf(input);
      let value: unknown = {};
      if (path === "/api/auth/me") {
        value = {
          handler_id: "HND-01",
          name: "Dana Whitfield",
          can_approve_over_limit: true,
        };
      }
      if (path === "/api/claims") value = [];
      if (path === "/api/runs/current") value = null;
      if (path === "/api/instructions") value = { claim_instructions: "" };
      return Promise.resolve(new Response(JSON.stringify(value)));
    }),
  );
  render(<App />);
  fireEvent.change(await screen.findByLabelText("Email address"), {
    target: { value: "dana.whitfield@undercover.example" },
  });
  fireEvent.change(screen.getByLabelText("Password"), {
    target: { value: "test-password" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Sign in" }));
  expect((await screen.findByRole("alert")).textContent).toContain(
    "Sign-in failed",
  );
  authState.signInError = false;
  fireEvent.click(screen.getByRole("button", { name: "Sign in" }));
  expect(await screen.findByText("Signed in as Dana Whitfield")).toBeDefined();
  expect(screen.queryByText(/sign up/i)).toBeNull();
});

it("explains why a handler cannot sign off an over-limit payout", async () => {
  const held = claim("waiting_for_signoff");
  vi.stubGlobal(
    "fetch",
    vi.fn((input: RequestInfo | URL) => {
      const path = pathOf(input);
      let value: unknown = held;
      if (path === "/api/auth/me") {
        value = {
          handler_id: "HND-02",
          name: "Marcus Oyelaran",
          can_approve_over_limit: false,
        };
      }
      if (path === "/api/claims") value = [held];
      if (path === "/api/instructions")
        value = { claim_instructions: "Instructions." };
      if (path === "/api/runs/current") value = null;
      return Promise.resolve(new Response(JSON.stringify(value)));
    }),
  );
  render(<App />);
  fireEvent.click(await screen.findByText("Delayed flight"));
  expect(
    await screen.findByText("Only a senior handler can sign off this payout."),
  ).toBeDefined();
  expect(screen.queryByRole("button", { name: "Sign off" })).toBeNull();
});

it("renders the claims workspace, queue states and activity", async () => {
  const records = [
    "waiting",
    "in_progress",
    "waiting_for_signoff",
    "decided",
  ].map((status, index) => ({
    ...claim(status),
    claim_id: `CLM-100${String(index + 1)}`,
  }));
  vi.stubGlobal(
    "fetch",
    vi.fn((input: RequestInfo | URL) => {
      const path = pathOf(input);
      let value: unknown = records[0];
      if (path === "/api/auth/me")
        value = { name: "Dana Whitfield", can_approve_over_limit: true };
      if (path === "/api/claims") value = records;
      if (path === "/api/instructions")
        value = {
          queue_instructions: "Choose and order waiting claims.",
          claim_instructions: "Follow policy wording and claims manual.",
        };
      if (path === "/api/runs/current")
        value = {
          run_id: "run-1",
          status: "in_progress",
          summary: "",
          items: [
            {
              claim_id: "CLM-1001",
              description: "Review claim",
              status: "to_do",
            },
            {
              claim_id: "CLM-1002",
              description: "Check claim",
              status: "in_progress",
            },
            {
              claim_id: "CLM-1003",
              description: "Finish claim",
              status: "done",
            },
            {
              claim_id: "CLM-1004",
              description: "Handler review",
              status: "handler",
            },
          ],
        };
      return Promise.resolve(new Response(JSON.stringify(value)));
    }),
  );
  render(<App />);
  expect(await screen.findByText("CLM-1001")).toBeDefined();
  expect(await screen.findByText("Dispatch")).toBeDefined();
  expect(screen.getByText(/Review claim/)).toBeDefined();
  const runPlan = screen.getByLabelText("Current agent run");
  for (const status of ["to do", "in progress", "done", "handler"])
    expect(within(runPlan).getByText(status)).toBeDefined();
  fireEvent.click(screen.getByRole("button", { name: /CLM-1001/ }));
  expect(await screen.findByText("The flight was delayed.")).toBeDefined();
  expect(screen.getByText("Claim received.")).toBeDefined();
  expect(screen.getByText("Context used")).toBeDefined();
  expect(screen.getByText("claims_manual.md")).toBeDefined();
  expect(
    screen.getAllByText("read_section: Claims manual section 4."),
  ).toHaveLength(1);
  expect(screen.queryByRole("textbox")).toBeNull();
  expect(screen.getByText("Hotel receipt")).toBeDefined();
  expect(screen.getByText("Customer claim history")).toBeDefined();
  expect(screen.getByText("CLM-0412 · Checked bag arrived late")).toBeDefined();
  expect(screen.getByText("Read policy wording")).toBeDefined();
  expect(screen.getByRole("button", { name: "Configuration" })).toBeDefined();
  expect(screen.getByRole("button", { name: "Settings" })).toBeDefined();
  const queue = within(screen.getByLabelText("Claims queue"));
  for (const status of [
    "waiting",
    "in progress",
    "waiting for signoff",
    "decided",
  ])
    expect(queue.getAllByText(status).length).toBeGreaterThan(0);
});

it("starts an agent review through the work API", async () => {
  const fetchMock = vi.fn((input: RequestInfo | URL) => {
    const path = pathOf(input);
    let value: unknown = claim();
    if (path === "/api/auth/me")
      value = { name: "Dana Whitfield", can_approve_over_limit: true };
    if (path === "/api/claims") value = [claim()];
    if (path === "/api/instructions")
      value = {
        queue_instructions: "Queue rules.",
        claim_instructions: "Claim rules.",
      };
    if (path === "/api/runs/current") value = null;
    if (path.endsWith("/work")) value = { status: "queued" };
    return Promise.resolve(new Response(JSON.stringify(value)));
  });
  vi.stubGlobal("fetch", fetchMock);
  render(<App />);
  fireEvent.click(await screen.findByText("Delayed flight"));
  fireEvent.click(await screen.findByText("Start agent review"));
  await waitFor(() => {
    expect(fetchMock).toHaveBeenCalledWith(
      "/api/claims/CLM-1001/work",
      expect.objectContaining({ method: "POST" }),
    );
  });
});

it("exposes sign-off and payment only for an eligible approval", async () => {
  const signoff = claim("waiting_for_signoff");
  const fetchMock = vi.fn((input: RequestInfo | URL) => {
    const path = pathOf(input);
    let value: unknown = signoff;
    if (path === "/api/auth/me")
      value = { name: "Dana Whitfield", can_approve_over_limit: true };
    if (path === "/api/claims") value = [signoff];
    if (path === "/api/instructions")
      value = {
        queue_instructions: "Queue rules.",
        claim_instructions: "Claim rules.",
      };
    if (path === "/api/runs/current") value = null;
    return Promise.resolve(new Response(JSON.stringify(value)));
  });
  vi.stubGlobal("fetch", fetchMock);
  render(<App />);
  fireEvent.click(await screen.findByText("Delayed flight"));
  expect(await screen.findByText("Sign off")).toBeDefined();
  fireEvent.click(screen.getByText("Sign off"));
  await waitFor(() => {
    expect(fetchMock).toHaveBeenCalledWith(
      "/api/claims/CLM-1001/signoff",
      expect.objectContaining({ method: "POST" }),
    );
  });
});

it("refreshes the active run while the queue is open", async () => {
  let status = "to_do";
  const fetchMock = vi.fn((input: RequestInfo | URL) => {
    const path = pathOf(input);
    let value: unknown = [claim()];
    if (path === "/api/auth/me")
      value = { name: "Dana Whitfield", can_approve_over_limit: true };
    if (path === "/api/instructions")
      value = { queue_instructions: "Queue.", claim_instructions: "Claim." };
    if (path === "/api/runs/current")
      value = {
        run_id: "run-1",
        status: "in_progress",
        summary: "",
        items: [{ claim_id: "CLM-1001", description: "Review", status }],
      };
    return Promise.resolve(new Response(JSON.stringify(value)));
  });
  vi.stubGlobal("fetch", fetchMock);
  vi.useFakeTimers();
  render(<App />);
  await act(async () => {
    await Promise.resolve();
    await Promise.resolve();
  });
  expect(screen.getByText("Dispatch")).toBeDefined();
  const previousCalls = fetchMock.mock.calls.length;
  status = "done";
  await act(async () => {
    await vi.advanceTimersByTimeAsync(1500);
  });
  expect(fetchMock.mock.calls.length).toBeGreaterThan(previousCalls);
  expect(
    within(screen.getByLabelText("Current agent run")).getByText("done"),
  ).toBeDefined();
});

it("starts a dispatch with the selected concurrency", async () => {
  const fetchMock = vi.fn((input: RequestInfo | URL) => {
    const path = pathOf(input);
    let value: unknown = null;
    if (path === "/api/auth/me")
      value = { name: "Dana Whitfield", can_approve_over_limit: true };
    if (path === "/api/claims") value = [claim()];
    if (path === "/api/instructions") {
      value = {
        queue_instructions: "Dispatch claims.",
        claim_instructions: "Claim.",
      };
    }
    return Promise.resolve(new Response(JSON.stringify(value)));
  });
  vi.stubGlobal("fetch", fetchMock);
  render(<App />);
  const input = await screen.findByLabelText("Claim agents at once");
  fireEvent.change(input, { target: { value: "5" } });
  fireEvent.click(screen.getByRole("button", { name: "Start dispatch" }));
  await waitFor(() => {
    expect(fetchMock).toHaveBeenCalledWith(
      "/api/dispatch",
      expect.objectContaining({
        method: "POST",
        body: JSON.stringify({ concurrency: 5 }),
      }),
    );
  });
});

it("starts and reviews an evaluation on the Scoreboard", async () => {
  const evaluation = {
    run_id: "eval-1",
    status: "complete",
    concurrency: 5,
    dataset: "held_out",
    size: "tiny",
    model: "openai/gpt-6-luna",
    reasoning_effort: "low",
    summary: "Complete",
    items: [],
    metrics: {
      decision_accuracy: 0.8,
      accuracy: 0.6,
      cost_of_mistakes: 100,
      grade: null,
      judge_cost: 0,
      straight_through: 0.8,
      model_cost_per_claim: 0.01,
      time_per_claim: 2,
      run_seconds: 10,
    },
    claims: [
      {
        claim: { claim_id: "CLM-COPY-1", status: "decided" },
        agent: { decision: "approve", payout: 90, reason: "Agent." },
        handler: { decision: "approve", payout: 90, reason: "Handler." },
        decision_accuracy: true,
        accuracy: true,
        mistake_cost: 0,
        grade: null,
        letter: null,
        same_grounds: null,
        same_section: null,
      },
    ],
  };
  const fetchMock = vi.fn((input: RequestInfo | URL) => {
    const path = pathOf(input);
    let value: unknown = null;
    if (path === "/api/auth/me")
      value = { name: "Dana Whitfield", can_approve_over_limit: true };
    if (path === "/api/claims") value = [claim()];
    if (path === "/api/claims/CLM-COPY-1")
      value = { ...claim("decided"), evaluation_id: "eval-1" };
    if (path === "/api/instructions")
      value = { queue_instructions: "Dispatch.", claim_instructions: "Claim." };
    if (path === "/api/evaluations") value = [evaluation];
    if (path === "/api/evaluations/eval-1") value = evaluation;
    return Promise.resolve(new Response(JSON.stringify(value)));
  });
  vi.stubGlobal("fetch", fetchMock);
  render(<App />);
  fireEvent.click(await screen.findByRole("button", { name: "Scoreboard" }));
  fireEvent.change(await screen.findByLabelText("Set"), {
    target: { value: "held_out" },
  });
  fireEvent.change(screen.getByLabelText("Claims"), {
    target: { value: "tiny" },
  });
  fireEvent.change(screen.getByLabelText("Claim agents at once"), {
    target: { value: "5" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Start evaluation" }));
  await waitFor(() => {
    expect(fetchMock).toHaveBeenCalledWith(
      "/api/evaluations/start",
      expect.objectContaining({
        method: "POST",
        body: JSON.stringify({
          dataset: "held_out",
          size: "tiny",
          concurrency: 5,
        }),
      }),
    );
  });
  fireEvent.click(
    await screen.findByRole("button", { name: /held_out · tiny/ }),
  );
  expect(await screen.findByText("Decision accuracy")).toBeDefined();
  expect(screen.getByText("Cost of mistakes")).toBeDefined();
  fireEvent.click(screen.getByRole("button", { name: "Open claim" }));
  expect(await screen.findByText("The flight was delayed.")).toBeDefined();
  expect(
    screen.getByText("Evaluation claim. Handler actions are unavailable."),
  ).toBeDefined();
  expect(screen.queryByRole("button", { name: "Sign off" })).toBeNull();
});
