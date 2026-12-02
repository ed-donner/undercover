import {
  act,
  cleanup,
  fireEvent,
  render,
  screen,
  within,
} from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import type { ClaimDetail, ClaimSummary } from "./api";
import { App } from "./App";

const id = "CLM-1001";
const waiting: ClaimSummary = {
  claim_id: id,
  summary: "Flight canceled",
  amount_claimed_cents: 42000,
  status: "waiting",
  outcome: null,
};

const claim = {
  ...waiting,
  claim_type: "trip_delay",
  incident_date: "2026-06-18",
  submitted_on: "2026-06-24",
  incident_location: "Rome, Italy",
  story: "Our flight from Rome was canceled.",
  items: [{ description: "Hotel", category: "hotel", amount_cents: 42000 }],
  documents: [
    { name: "Carrier notice", type: "notice", content: "Departure canceled." },
  ],
  customer: {
    customer_id: "CUS-3001",
    name: "Maya Patel",
    email: "maya@example.test",
    phone: "555-0123",
    date_of_birth: "1990-01-01",
    customer_since: "2020-01-01",
    address: { street: "1 Main St", city: "Austin", state: "TX", zip: "78701" },
    previous_claims: [
      {
        claim_id: "CLM-001",
        claim_type: "baggage_delay",
        filed_on: "2025-05-22",
        incident_date: "2025-05-21",
        outcome: "approved",
        summary: "Baggage arrived a day late",
        amount_paid_cents: 4500,
      },
    ],
  },
  policy: {
    policy_id: "POL-2001",
    purchased_on: "2026-06-01",
    status: "active",
    sold_through: "Website",
    travelers: ["Maya Patel"],
    trip: {
      destination: "Rome, Italy",
      departs_on: "2026-06-10",
      returns_on: "2026-06-18",
      trip_cost_cents: 115000,
    },
  },
  plan: { name: "UnderCover Premium" },
  add_ons: [],
  decision: {
    outcome: "approve",
    payout_cents: 42000,
    reason: "The carrier confirmed the delay. Hotel costs are eligible.",
    policy_section: 3,
    policy_title: "Trip Delay",
    policy_wording_version: "2026.1",
    decided_at: "2026-06-24T11:30:00Z",
  },
  sign_off: null,
  payment: { amount_cents: 42000, paid_at: "2026-06-24T11:31:00Z" },
  activity: [
    {
      event_id: 1,
      thread_id: "run",
      event_type: "claim_read",
      occurred_at: "2026-06-24T11:29:00Z",
    },
  ],
} satisfies ClaimDetail;

function go(route: string) {
  window.history.replaceState(null, "", route);
  fireEvent(window, new Event("hashchange"));
}

afterEach(() => {
  cleanup();
  window.history.replaceState(null, "", "/");
  vi.unstubAllGlobals();
});

it("shows waiting, processing, sign-off and the actual completed outcomes", async () => {
  const rows = [
    waiting,
    { ...waiting, claim_id: "CLM-1002", status: "in_progress" },
    {
      ...waiting,
      claim_id: "CLM-1003",
      status: "waiting_for_sign_off",
      outcome: "approve",
    },
    ...["approve", "decline", "refer"].map((outcome, index) => ({
      ...waiting,
      claim_id: `CLM-${String(index + 1004)}`,
      status: "decided",
      outcome,
    })),
  ];
  vi.stubGlobal("fetch", vi.fn().mockResolvedValue(Response.json(rows)));
  render(<App />);
  const expected = [
    "Waiting",
    "In progress",
    "Waiting for sign-off",
    "Approved",
    "Declined",
    "Referred",
  ];
  for (const [index, label] of expected.entries()) {
    const row = await screen.findByRole("row", {
      name: new RegExp(`CLM-${String(1001 + index)}`),
    });
    expect(within(row).getByText(label)).toBeTruthy();
    expect(within(row).getByText("$420.00")).toBeTruthy();
    expect(within(row).queryByText("Decided")).toBeNull();
  }
});

it("shows loading and an empty queue", async () => {
  vi.stubGlobal("fetch", vi.fn().mockResolvedValue(Response.json([])));
  render(<App />);
  expect(screen.getByRole("status").textContent).toBe("Loading claims…");
  expect(await screen.findByText("No claims in the queue.")).toBeTruthy();
});

it("shows API failures", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn().mockResolvedValue(new Response(null, { status: 503 })),
  );
  render(<App />);
  expect((await screen.findByRole("alert")).textContent).toContain(
    "backend returned 503",
  );
});

it("opens full evidence, the policy citation and the recorded activity", async () => {
  go("#/claims/CLM-1001");
  vi.stubGlobal("fetch", vi.fn().mockResolvedValue(Response.json(claim)));
  render(<App />);
  expect(
    await screen.findByRole("heading", { name: "Flight canceled" }),
  ).toBeTruthy();
  expect(screen.getByText("Section 3 · Trip Delay")).toBeTruthy();
  expect(
    screen.getByText(
      "The carrier confirmed the delay. Hotel costs are eligible.",
    ),
  ).toBeTruthy();
  expect(screen.getByText("Departure canceled.")).toBeTruthy();
  expect(screen.getByText("Baggage arrived a day late")).toBeTruthy();
  expect(screen.getByText("Simulated payment recorded · $420.00")).toBeTruthy();
  expect(
    screen.getByText("Read claim, policy and customer history"),
  ).toBeTruthy();
});

it("cancels a stale claim request on navigation to another claim", async () => {
  go("#/claims/CLM-1001");
  let oldSignal: AbortSignal | null | undefined;
  let finishOld = vi.fn<(response: Response) => void>();
  const fetch = vi.fn((path: string, request: RequestInit) => {
    if (path.endsWith(id)) {
      oldSignal = request.signal;
      return new Promise<Response>((resolve) => {
        finishOld = vi.fn(resolve);
      });
    }
    return Promise.resolve(
      Response.json({ ...claim, claim_id: "CLM-1002", summary: "Other claim" }),
    );
  });
  vi.stubGlobal("fetch", fetch);
  render(<App />);
  expect(screen.getByRole("status").textContent).toContain("CLM-1001");
  go("#/claims/CLM-1002");
  expect(
    await screen.findByRole("heading", { name: "Other claim" }),
  ).toBeTruthy();
  expect(oldSignal?.aborted).toBe(true);
  await act(async () => {
    finishOld(Response.json(claim));
    await Promise.resolve();
  });
  expect(screen.queryByRole("heading", { name: "Flight canceled" })).toBeNull();
});

it("shows the canonical instructions without editing controls", async () => {
  go("#/instructions");
  vi.stubGlobal(
    "fetch",
    vi
      .fn()
      .mockResolvedValue(Response.json({ text: "Use the published policy." })),
  );
  render(<App />);
  expect(await screen.findByText("Use the published policy.")).toBeTruthy();
  expect(screen.queryByRole("textbox")).toBeNull();
  expect(screen.queryByRole("button", { name: "Save" })).toBeNull();
});

const approved = { ...claim.decision, payout_cents: 100001 };
const pending: ClaimDetail = {
  ...claim,
  status: "waiting_for_sign_off",
  decision: approved,
  payment: null,
};

function handlerFlow(failure?: "sign-off" | "payment") {
  let saved = pending;
  const calls: { operation: string; body: unknown }[] = [];
  const handler = {
    handler_id: "HND-01",
    name: "Dana Whitfield",
    can_approve_over_limit: true,
  };
  const fetch = vi.fn((path: string, options: RequestInit = {}) => {
    if (path === "/api/handlers") {
      return Promise.resolve(
        Response.json([
          handler,
          {
            handler_id: "HND-02",
            name: "Ineligible handler",
            can_approve_over_limit: false,
          },
        ]),
      );
    }
    if (options.method !== "POST") return Promise.resolve(Response.json(saved));
    const operation = path.split("/").at(-1) ?? "";
    const body: unknown =
      typeof options.body === "string" ? JSON.parse(options.body) : null;
    calls.push({ operation, body });
    if (operation === failure) {
      failure = undefined;
      return Promise.resolve(
        Response.json({ detail: "Try again." }, { status: 409 }),
      );
    }
    if (operation === "sign-off") {
      saved = {
        ...saved,
        status: "decided",
        sign_off: {
          handler_id: handler.handler_id,
          handler_name: handler.name,
          signed_at: "2026-06-24T11:32:00Z",
        },
      };
      return Promise.resolve(Response.json({ sign_off: saved.sign_off }));
    }
    saved = {
      ...saved,
      payment: { amount_cents: 100001, paid_at: "2026-06-24T11:33:00Z" },
    };
    return Promise.resolve(Response.json(saved.payment));
  });
  vi.stubGlobal("fetch", fetch);
  return calls;
}

async function selectHandler() {
  const select = await screen.findByRole("combobox", { name: "Handler" });
  expect(
    screen.queryByRole("option", { name: "Ineligible handler" }),
  ).toBeNull();
  fireEvent.change(select, { target: { value: "HND-01" } });
  fireEvent.click(screen.getByRole("button", { name: "Sign off and pay" }));
}

it("requests the exact payment after successful handler sign-off", async () => {
  const calls = handlerFlow();
  go("#/claims/CLM-1001");
  render(<App />);
  expect(await screen.findByText("Waiting for sign-off")).toBeTruthy();
  expect(
    screen.queryByRole("button", { name: "Retry simulated payment" }),
  ).toBeNull();
  await selectHandler();
  expect(
    await screen.findByText("Simulated payment recorded · $1,000.01"),
  ).toBeTruthy();
  expect(screen.getByText("Signed off by Dana Whitfield")).toBeTruthy();
  expect(calls).toEqual([
    { operation: "sign-off", body: { handler_id: "HND-01" } },
    { operation: "payment", body: { amount_cents: 100001 } },
  ]);
  expect(
    screen.queryByRole("button", { name: "Retry simulated payment" }),
  ).toBeNull();
});

it("shows sign-off rejection without requesting payment", async () => {
  const calls = handlerFlow("sign-off");
  go("#/claims/CLM-1001");
  render(<App />);
  await selectHandler();
  expect((await screen.findByRole("alert")).textContent).toContain(
    "Could not record sign-off.",
  );
  expect(calls.map(({ operation }) => operation)).toEqual(["sign-off"]);
});

it("recovers payment after sign-off and a refresh", async () => {
  const calls = handlerFlow("payment");
  go("#/claims/CLM-1001");
  const view = render(<App />);
  await selectHandler();
  expect((await screen.findByRole("alert")).textContent).toContain(
    "Could not record payment.",
  );
  expect(await screen.findByText("Signed off by Dana Whitfield")).toBeTruthy();
  view.unmount();
  render(<App />);
  fireEvent.click(
    await screen.findByRole("button", { name: "Retry simulated payment" }),
  );
  expect(
    await screen.findByText("Simulated payment recorded · $1,000.01"),
  ).toBeTruthy();
  expect(calls.map(({ operation }) => operation)).toEqual([
    "sign-off",
    "payment",
    "payment",
  ]);
});

it.each(["waiting", "in_progress", "decline", "refer", "boundary", "paid"])(
  "offers the correct actions for %s",
  async (scenario) => {
    const state = {
      ...claim,
      payment: null,
      decision: null,
      status: "waiting",
    } satisfies ClaimDetail;
    let saved: ClaimDetail = state;
    if (scenario === "boundary" || scenario === "paid") {
      saved = { ...claim, status: "decided" };
      if (scenario === "boundary") {
        saved = {
          ...saved,
          decision: { ...approved, payout_cents: 100000 },
          payment: null,
        };
      }
    }
    if (scenario === "decline" || scenario === "refer") {
      saved = {
        ...state,
        status: "decided",
        decision: { ...approved, outcome: scenario, payout_cents: 0 },
      };
    }
    if (scenario === "in_progress") saved = { ...state, status: "in_progress" };
    go("#/claims/CLM-1001");
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(Response.json(saved)));
    render(<App />);
    expect(
      await screen.findByRole("heading", { name: "Agent decision" }),
    ).toBeTruthy();
    expect(
      screen.queryByRole("button", { name: "Sign off and pay" }),
    ).toBeNull();
    expect(
      Boolean(
        screen.queryByRole("button", { name: "Retry simulated payment" }),
      ),
    ).toBe(scenario === "boundary");
  },
);
