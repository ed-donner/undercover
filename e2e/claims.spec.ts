import { expect, test, type APIRequestContext } from "@playwright/test";

interface E2EClaim {
  claim_id: string;
  summary: string;
  status: string;
  amount_claimed: number;
  story: string;
  items: { description: string; amount: number }[];
  documents: { name: string; content: string }[];
  activity: {
    kind: string;
    name: string;
    message: string;
    details: Record<string, unknown>;
    sources: {
      file: string;
      system: string;
      owner: string;
      reviewed: string;
    }[];
  }[];
  evidence_read: string[];
  decision: {
    decision: string;
    payout: number;
    reason: string;
    section?: string;
    decided_by?: string;
    decided_at?: string;
    manual_version?: string;
    calculation?: { step: string; amount: number }[];
  } | null;
  signed_off: boolean;
  signed_off_by: string | null;
  signed_off_at: string | null;
  paid_by: string | null;
  paid_at: string | null;
  paid_amount: number | null;
  policy: {
    plan: string;
    purchased_on: string;
    add_ons: string[];
    travelers: string[];
    trip: {
      destination: string;
      departs_on: string;
      returns_on: string;
      trip_cost: number;
    };
  };
  customer: {
    name: string;
    previous_claims: {
      claim_id: string;
      filed_on: string;
      summary: string;
      outcome: string;
      amount_paid: number;
    }[];
  };
}

interface DecisionInput {
  decision: string;
  payout: number;
  reason: string;
}

function assertDefined<T>(value: T | undefined): asserts value is T {
  if (value === undefined) throw new Error("Expected a defined value");
}

async function recordDecision(
  request: APIRequestContext,
  api: string,
  claimId: string,
  decision: DecisionInput,
): Promise<Awaited<ReturnType<APIRequestContext["post"]>>> {
  if (decision.decision === "approve") {
    const claim = (await (
      await request.get(`${api}/claims/${claimId}`, { headers: agentHeaders })
    ).json()) as { plan: { deductible: number } };
    const calculation = await request.post(`${api}/claims/${claimId}/payout`, {
      headers: agentHeaders,
      data: {
        benefit: "emergency_medical",
        lines: [
          {
            description: "E2E eligible expense",
            amount: decision.payout + claim.plan.deductible,
            kind: "expense",
          },
        ],
        paid_by_others: 0,
      },
    });
    expect(calculation.ok()).toBeTruthy();
    expect(((await calculation.json()) as { payout: number }).payout).toBe(
      decision.payout,
    );
  }
  return request.post(`${api}/claims/${claimId}/decision`, {
    headers: agentHeaders,
    data: {
      decision: decision.decision,
      payout: decision.payout,
      section: "Policy wording section 3",
      reason: decision.reason,
      decided_by: "E2E test",
    },
  });
}

async function signIn(page: import("@playwright/test").Page): Promise<void> {
  await page.goto("/");
  await expect(
    page.getByRole("heading", { name: "Handler sign-in" }),
  ).toBeVisible();
  await expect(page.getByText(/sign up/i)).toHaveCount(0);
  await page
    .getByLabel("Email address")
    .fill("dana.whitfield@undercover.example");
  await page.getByLabel("Password").fill("test-password");
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.getByText("Signed in as Dana Whitfield")).toBeVisible();
}

const agentHeaders = {
  "X-API-Key": "e2e-undercover-api-key-32-characters-long",
};

test("handler reviews a claim and signs off and pays the approved amount", async ({
  page,
}) => {
  const claim: E2EClaim = {
    claim_id: "CLM-1001",
    summary: "Delayed flight",
    status: "waiting",
    amount_claimed: 1200,
    story: "My flight home was delayed overnight.",
    items: [{ description: "Airport hotel", amount: 1200 }],
    documents: [{ name: "Hotel receipt", content: "Paid $1,200." }],
    activity: [
      {
        kind: "status",
        name: "UnderCover",
        message: "Claim received.",
        details: {},
        sources: [],
      },
    ],
    evidence_read: [
      "Read policy section 3.",
      "Read manual section 6. Working out the payout.",
    ],
    decision: null,
    signed_off: false,
    signed_off_by: null,
    signed_off_at: null,
    paid_amount: null,
    paid_by: null,
    paid_at: null,
    policy: {
      plan: "premium",
      purchased_on: "2026-04-22",
      add_ons: [],
      travelers: ["Maya Patel"],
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
  };
  await page.route("**/api/**", async (route) => {
    const url = new URL(route.request().url());
    const method = route.request().method();
    if (url.pathname === "/api/auth/me")
      return route.fulfill({
        json: {
          handler_id: "HND-01",
          name: "Dana Whitfield",
          can_approve_over_limit: true,
        },
      });
    if (url.pathname === "/api/claims" && method === "GET")
      return route.fulfill({ json: [claim] });
    if (url.pathname === "/api/instructions")
      return route.fulfill({
        json: {
          claim_instructions:
            "Follow policy wording and manual. Never pay claims.",
        },
      });
    if (url.pathname === "/api/runs/current")
      return route.fulfill({
        json: {
          run_id: "run-test",
          status: "in_progress",
          summary: "CLM-1001: approve $1,200.00",
          items: [
            {
              claim_id: "CLM-1001",
              description: "Review claim",
              status: "done",
            },
          ],
        },
      });
    if (url.pathname.endsWith("/work")) {
      claim.status = "waiting_for_signoff";
      claim.activity.push(
        {
          kind: "lookup",
          name: "read_section",
          message: "Claims manual section 6.",
          details: { document: "claims_manual", number: 6 },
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
          kind: "tool_call",
          name: "record_decision",
          message: "Called record_decision.",
          details: {},
          sources: [],
        },
        {
          kind: "decision",
          name: "UnderCover Agent",
          message: "Decision recorded: approve.",
          details: {},
          sources: [],
        },
      );
      claim.decision = {
        decision: "approve",
        payout: 1200,
        reason: "Section 3 covers this delay. The receipt supports $1,200.",
        section: "Policy wording section 3",
        decided_by: "UnderCover Agent, configuration v1",
        decided_at: "2026-08-28T10:00:00+00:00",
        manual_version: "2026.2",
        calculation: [
          { step: "Hotel and meals", amount: 1350 },
          { step: "Less the deductible", amount: -150 },
        ],
      };
      return route.fulfill({ json: { status: "queued" } });
    }
    if (url.pathname.endsWith("/signoff")) {
      claim.status = "decided";
      claim.signed_off = true;
      claim.signed_off_by = "Claims handler";
      claim.paid_amount = 1200;
      claim.paid_by = "Claims handler";
      claim.paid_at = new Date().toISOString();
      return route.fulfill({ json: claim });
    }
    if (url.pathname === "/api/claims/CLM-1001")
      return route.fulfill({ json: claim });
    return route.fulfill({ status: 404, json: { detail: "Not found" } });
  });

  await signIn(page);
  await expect(
    page.getByRole("heading", { name: "Claims desk" }),
  ).toBeVisible();
  await page.getByRole("button", { name: /CLM-1001/ }).click();
  await expect(
    page.getByText("My flight home was delayed overnight."),
  ).toBeVisible();
  await expect(
    page.getByText("CLM-0412 · Checked bag arrived late"),
  ).toBeVisible();
  await expect(page.getByText("Trip: Rome, Italy")).toBeVisible();
  await expect(page.getByRole("heading", { name: "Dispatch" })).toBeVisible();
  await expect(page.getByText("CLM-1001: approve $1,200.00")).toBeVisible();
  await page.getByText("Read policy wording").click();
  await page.getByRole("button", { name: "Start agent review" }).click();
  await expect(
    page.getByText(/read_section: Claims manual section 6\./),
  ).toBeVisible();
  await expect(page.getByText("Context used")).toBeVisible();
  await expect(page.getByText("claims_manual.md")).toBeVisible();
  await expect(page.getByText("Payout calculation")).toBeVisible();
  await expect(page.getByText("Policy wording section 3")).toBeVisible();
  await expect(
    page.getByText("record_decision", { exact: true }),
  ).toBeVisible();
  await expect(
    page.getByText("Section 3 covers this delay. The receipt supports $1,200."),
  ).toBeVisible();
  await expect(
    page.getByRole("button", { name: /Record payment/ }),
  ).toHaveCount(0);
  await page.getByRole("button", { name: "Sign off" }).click();
  await expect(
    page.getByText(/Paid \$1,200.00 by Claims handler/),
  ).toBeVisible();
  await expect(
    page.getByText("Follow policy wording and manual. Never pay claims."),
  ).toBeVisible();
  await expect(page.getByText(/sign in/i)).toHaveCount(0);
  await expect(page.getByText(/message (the )?customer/i)).toHaveCount(0);
  await expect(
    page.getByLabel("Claims queue").getByText("decided"),
  ).toBeVisible();
  await page.getByRole("button", { name: "Sign out" }).click();
  await expect(
    page.getByRole("heading", { name: "Handler sign-in" }),
  ).toBeVisible();
});

test("a dashboard sign-off reaches the agent stand-in and records payment", async ({
  page,
  request,
}) => {
  const api = "http://127.0.0.1:8000/api";
  const base = `${api}/claims/CLM-1001`;
  await request.post(`${base}/start`, { headers: agentHeaders });
  const decision = await recordDecision(request, api, "CLM-1001", {
    decision: "approve",
    payout: 1200,
    reason:
      "Section 3 covers the delay. The hotel receipt supports the expense.",
  });
  expect(decision.ok()).toBeTruthy();

  await signIn(page);
  await page.getByRole("button", { name: /CLM-1001/ }).click();
  await page.getByRole("button", { name: "Sign off" }).click();
  await expect(page.getByText(/Paid \$1,200.00 by Dana Whitfield/)).toBeVisible(
    {
      timeout: 5000,
    },
  );
  const claim = (await (
    await request.get(base, { headers: agentHeaders })
  ).json()) as E2EClaim;
  expect(claim.signed_off).toBe(true);
  expect(claim.paid_amount).toBe(1200);
  expect(claim.paid_by).toBe("Dana Whitfield");
  expect(claim.paid_at).toBeTruthy();
});

test("dispatch and evaluation choices reach the agent service stand-in", async ({
  page,
  request,
}) => {
  await signIn(page);
  await page.getByLabel("Claim agents at once").fill("2");
  const dispatchResponse = page.waitForResponse((response) =>
    response.url().endsWith("/api/dispatch"),
  );
  await page.getByRole("button", { name: "Start dispatch" }).click();
  const dispatchResult = await dispatchResponse;
  expect(dispatchResult.ok(), await dispatchResult.text()).toBeTruthy();
  await expect
    .poll(async () => {
      const response = await request.get("http://127.0.0.1:8003/calls");
      const calls = (await response.json()) as {
        body: Record<string, unknown>;
      } | null;
      return calls?.body ?? null;
    })
    .toEqual({ concurrency: 2 });

  await page.getByRole("button", { name: "Scoreboard" }).click();
  await page.getByLabel("Set").selectOption("held_out");
  await page.getByLabel("Claims").selectOption("tiny");
  await page.getByLabel("Claim agents at once").fill("5");
  await page.getByRole("button", { name: "Start evaluation" }).click();
  await expect
    .poll(async () => {
      const response = await request.get("http://127.0.0.1:8003/calls");
      const calls = (await response.json()) as {
        body: Record<string, unknown>;
      };
      return calls.body;
    })
    .toEqual({ dataset: "held_out", size: "tiny", concurrency: 5 });
});

test("Scoreboard shows an evaluation played out through the backend API", async ({
  page,
  request,
}) => {
  const api = "http://127.0.0.1:8000/api";
  const queueResponseBefore = await request.get(`${api}/claims`, {
    headers: agentHeaders,
  });
  const queueBefore = (await queueResponseBefore.json()) as unknown[];
  const created = await request.post(`${api}/evaluations/create`, {
    headers: agentHeaders,
    data: { dataset: "queue", size: "tiny", concurrency: 3 },
  });
  expect(created.ok()).toBeTruthy();
  const evaluation = (await created.json()) as {
    run_id: string;
    claim_ids: string[];
  };

  for (const claimId of evaluation.claim_ids) {
    const result = (await (
      await request.get(`${api}/evaluations/${evaluation.run_id}`, {
        headers: agentHeaders,
      })
    ).json()) as {
      claims: {
        claim: { claim_id: string };
        handler: { decision: string; payout: number };
      }[];
    };
    const expected = result.claims.find(
      (item) => item.claim.claim_id === claimId,
    )?.handler;
    assertDefined(expected);
    await request.post(`${api}/claims/${claimId}/start`, {
      headers: agentHeaders,
    });
    const decision = await recordDecision(request, api, claimId, {
      decision: expected.decision,
      payout: expected.payout,
      reason:
        "Section 3 supports this outcome. The records support the amount.",
    });
    expect(decision.ok()).toBeTruthy();
  }
  await request.post(`${api}/runs/${evaluation.run_id}/complete`, {
    headers: agentHeaders,
    data: { message: "Evaluation completed." },
  });
  const queueResponseAfter = await request.get(`${api}/claims`, {
    headers: agentHeaders,
  });
  const queueAfter = (await queueResponseAfter.json()) as unknown[];
  expect(queueAfter).toHaveLength(queueBefore.length);

  await signIn(page);
  await page.getByRole("button", { name: "Scoreboard" }).click();
  await page
    .getByRole("button", { name: /queue · tiny · N=3 · complete/ })
    .click();
  await expect(page.getByText("Decision accuracy")).toBeVisible();
  await expect(page.getByText("Accuracy within $1")).toBeVisible();
  await expect(page.getByText("Cost of mistakes")).toBeVisible();
  await expect(page.getByRole("button", { name: "Open claim" })).toHaveCount(5);
});
