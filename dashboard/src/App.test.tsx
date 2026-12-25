import {
  act,
  cleanup,
  fireEvent,
  render,
  screen,
  within,
} from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { App } from "./App";
import type { Claim, State } from "./types";

function claim(state: State = "waiting", id = "CLM-1001"): Claim {
  return {
    claim_id: id,
    customer_name: "Maya Patel",
    state,
    thread_id: null,
    run_failed: false,
    source: {
      policy_id: "POL-2001",
      customer_id: "CUS-3001",
      claim_type: "trip_delay",
      summary: "Flight canceled",
      amount_claimed: 1000.01,
      story: "My flight was canceled and I stayed overnight.",
      items: [{ description: "Hotel", amount: 245 }],
      documents: [{ name: "Receipt", content: "Full hotel receipt text" }],
      missing: null,
    },
    decision: null,
    payment: null,
    sign_off: null,
  };
}

function setup(claims = [claim()]) {
  const data: Record<string, unknown> = {
    "/api/claims": claims,
    "/api/instructions": { text: "Read evidence and apply policy wording." },
    "/api/policy-wording": {
      text: "## 3. Trip Delay\nCovered delay expenses.\n## 10. How we work out your payment\nApply limits.",
    },
    "/api/policies/POL-2001": {
      plan: "premium",
      add_ons: [],
      trip: { trip_cost: 3000 },
    },
    "/api/customers/CUS-3001": {
      previous_claims: [{ summary: "Previous delayed bag", amount_paid: 140 }],
      eligible: true,
    },
    "/api/plans": { plans: [{ name: "Premium", baggage_max: 1500 }] },
  };
  for (const item of claims) {
    data[`/api/claims/${item.claim_id}`] = item;
    data[`/api/claims/${item.claim_id}/activity`] = [];
  }
  vi.stubGlobal(
    "fetch",
    vi.fn((path: string) =>
      Promise.resolve(new Response(JSON.stringify(data[path]))),
    ),
  );
  return data;
}

async function selectClaim() {
  fireEvent.click(await screen.findByRole("button", { name: /^CLM-1001/ }));
  return screen.findByRole("article", { name: "Claim detail" });
}

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  vi.useRealTimers();
});

it("shows loading, then an empty queue", async () => {
  setup([]);
  render(<App />);
  expect(screen.getByRole("status").textContent).toBe("Loading claims…");
  expect(await screen.findByText("No claims in the queue.")).toBeDefined();
});

it("shows a loading error", async () => {
  vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new Error("offline")));
  render(<App />);
  expect(await screen.findByRole("alert")).toHaveProperty(
    "textContent",
    "Could not load the latest data. Retrying automatically.",
  );
});

it("shows all four queue states and opens full evidence, policy and history", async () => {
  setup([
    claim(),
    claim("in_progress", "CLM-1002"),
    claim("waiting_for_sign_off", "CLM-1003"),
    claim("decided", "CLM-1004"),
  ]);
  render(<App />);
  await selectClaim();
  expect(await screen.findByText("Full hotel receipt text")).toBeDefined();
  expect(await screen.findByText("Previous delayed bag")).toBeDefined();
  expect(
    screen.getByText("My flight was canceled and I stayed overnight."),
  ).toBeDefined();
  expect(screen.getByText("Awaiting agent processing.")).toBeDefined();
  expect(screen.getByText("Not recorded")).toBeDefined();
  expect(screen.getByText("Yes")).toBeDefined();
  expect(screen.getByText("None")).toBeDefined();
  expect(screen.getAllByText("$1,000.01")).toHaveLength(5);
  expect(screen.getByText("$3,000.00")).toBeDefined();
  expect(screen.getByText("$140.00")).toBeDefined();
});

it.each(["approve", "decline", "refer"] as const)(
  "shows the %s decision and relevant policy text",
  async (outcome) => {
    const item = claim("decided");
    item.decision = {
      thread_id: "t",
      outcome,
      payout: "420.00",
      calculation: "245 + 95 + 80 = 420",
      explanation: "Covered delay. Receipts support the amount.",
      policy_references: [3, 10],
    };
    item.payment = { amount: "420.00", timestamp: "2026-06-24T10:00:00Z" };
    item.sign_off = {
      handler_id: "HND-01",
      amount: "420.00",
      timestamp: "2026-06-24",
      decision_id: 1,
    };
    const data = setup([item]);
    data["/api/claims/CLM-1001/activity"] = [
      {
        id: 1,
        timestamp: "2026-06-24T09:00:00Z",
        kind: "run_started",
        summary: "Agent run started",
        thread_id: "t",
      },
      {
        id: 2,
        timestamp: "2026-06-24T10:00:00Z",
        kind: "decision",
        summary: "Decision recorded",
        thread_id: "t",
      },
    ];
    render(<App />);
    const detail = await selectClaim();
    expect(await within(detail).findByText(outcome)).toBeDefined();
    expect(
      screen.getByText("Covered delay. Receipts support the amount."),
    ).toBeDefined();
    expect(screen.getByText("245 + 95 + 80 = 420")).toBeDefined();
    expect(screen.getByText("Sections 3, 10")).toBeDefined();
    expect(await screen.findByText(/Paid \$420.00/)).toBeDefined();
    expect(screen.getByText(/Signed off by HND-01/)).toBeDefined();
    expect(
      screen.getAllByText(/Covered delay expenses/).length,
    ).toBeGreaterThan(0);
    const events = within(
      screen.getByRole("list", { name: "Claim activity" }),
    ).queryAllByRole("listitem");
    expect(events.length).toBeGreaterThan(0);
  },
);

it("shows read-only instructions and allows closing them", async () => {
  setup();
  render(<App />);
  const button = screen.getByRole("button", { name: "Agent instructions" });
  fireEvent.click(button);
  expect(
    await screen.findByText("Read evidence and apply policy wording."),
  ).toBeDefined();
  expect(screen.queryByRole("textbox")).toBeNull();
  expect(button.getAttribute("aria-expanded")).toBe("true");
  fireEvent.click(button);
  expect(
    screen.queryByRole("region", { name: "Agent instructions" }),
  ).toBeNull();
});

it("polls activity and decisions and stops polling after unmount", async () => {
  vi.useFakeTimers();
  const item = claim("in_progress");
  const data = setup([item]);
  const view = render(<App />);
  await act(async () => {
    await Promise.resolve();
  });
  fireEvent.click(screen.getByRole("button", { name: /^CLM-1001/ }));
  await act(async () => {
    await Promise.resolve();
  });
  expect(screen.getByText("The agent is working on this claim.")).toBeDefined();
  item.state = "decided";
  item.decision = {
    thread_id: "t",
    outcome: "refer",
    payout: "0.00",
    calculation: "No payout pending evidence",
    explanation: "Evidence is missing. A handler must review.",
    policy_references: [11],
  };
  data["/api/claims/CLM-1001/activity"] = [
    {
      id: 1,
      timestamp: "2026-06-24",
      kind: "tool_action",
      summary: "Read policy evidence",
      thread_id: "t",
    },
  ];
  await act(async () => {
    await vi.advanceTimersByTimeAsync(1500);
  });
  expect(
    screen.getByText("Evidence is missing. A handler must review."),
  ).toBeDefined();
  expect(screen.getByText("Read policy evidence")).toBeDefined();
  expect(screen.getByText("Unpaid")).toBeDefined();
  view.unmount();
  expect(vi.getTimerCount()).toBe(0);
});

it("starts the selected row's processing without opening claim detail", async () => {
  setup();
  const original = globalThis.fetch;
  vi.stubGlobal(
    "fetch",
    vi.fn((path: string, options?: RequestInit) => {
      if (options?.method === "POST")
        return Promise.resolve(
          new Response(
            JSON.stringify({
              claim_id: "CLM-1001",
              thread_id: "new",
              state: "in_progress",
            }),
            { status: 202 },
          ),
        );
      return original(path);
    }),
  );
  render(<App />);
  fireEvent.click(
    await screen.findByRole("button", { name: "Process claim CLM-1001" }),
  );
  expect(
    await screen.findByRole("button", { name: /^CLM-1001.*In progress/ }),
  ).toBeDefined();
  expect(screen.queryByRole("article", { name: "Claim detail" })).toBeNull();
  expect(
    screen.queryByRole("button", { name: "Process claim CLM-1001" }),
  ).toBeNull();
});

it("does not let a stale poll restore the Process claim button after acceptance", async () => {
  vi.useFakeTimers();
  setup();
  const view = render(<App />);
  await act(async () => {
    await Promise.resolve();
  });
  const pending: { resolve?: (response: Response) => void } = {};
  vi.stubGlobal(
    "fetch",
    vi.fn((path: string, options?: RequestInit) => {
      if (options?.method === "POST")
        return Promise.resolve(
          new Response(
            JSON.stringify({
              claim_id: "CLM-1001",
              thread_id: "new",
              state: "in_progress",
            }),
            { status: 202 },
          ),
        );
      return new Promise<Response>((resolve) => {
        pending.resolve = resolve;
      });
    }),
  );
  await act(async () => {
    await vi.advanceTimersByTimeAsync(1500);
  });
  fireEvent.click(
    screen.getByRole("button", { name: "Process claim CLM-1001" }),
  );
  await act(async () => {
    await Promise.resolve();
  });
  expect(
    screen.getByRole("button", { name: /^CLM-1001.*In progress/ }),
  ).toBeDefined();
  await act(async () => {
    pending.resolve?.(new Response(JSON.stringify([claim()])));
    await Promise.resolve();
  });
  expect(
    screen.getByRole("button", { name: /^CLM-1001.*In progress/ }),
  ).toBeDefined();
  expect(
    screen.queryByRole("button", { name: "Process claim CLM-1001" }),
  ).toBeNull();
  view.unmount();
  expect(vi.getTimerCount()).toBe(0);
});
