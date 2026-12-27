import { expect, type APIRequestContext, test } from "@playwright/test";

async function post(request: APIRequestContext, path: string, data?: object) {
  return request.post(`/api/claims/${path}`, { data });
}

function decision(kind: string, payout: number) {
  return {
    decision: kind,
    payout,
    reason: "A test decision made through the API.",
    policy_section: "Section 4, Baggage Delay",
  };
}

test("the claim page follows the agent at work", async ({ page, request }) => {
  await page.goto("/#/claims/CLM-1004");
  await expect(page.getByRole("heading", { name: "CLM-1004" })).toBeVisible();
  await expect(page.getByText("No steps yet.")).toBeVisible();

  await post(request, "CLM-1004/start");
  await post(request, "CLM-1004/steps", {
    kind: "tool_call",
    text: 'get_claim(claim_id="CLM-1004")',
  });
  await post(request, "CLM-1004/steps", {
    kind: "message",
    text: "Reading the policy wording next.",
  });
  const steps = page.getByRole("region", { name: "The agent's steps" });
  await expect(page.locator(".title .chip")).toHaveText("In progress");
  await expect(steps.getByRole("listitem")).toHaveText([
    'Called get_claim(claim_id="CLM-1004")',
    "Reading the policy wording next.",
  ]);

  await post(request, "CLM-1004/decision", decision("refer", 0));
  const panel = page.getByRole("region", { name: "Decision" });
  await expect(page.locator(".title .chip")).toHaveText("Decided");
  await expect(panel.getByText("Referred")).toBeVisible();
  await expect(
    panel.getByText("A test decision made through the API."),
  ).toBeVisible();
  await expect(panel.getByText("Section 4, Baggage Delay")).toBeVisible();
});

test("the claim page shows what the agent read", async ({ page, request }) => {
  await page.goto("/#/claims/CLM-1006");
  const reads = page.getByRole("region", { name: "What the agent read" });
  await expect(reads.getByText("Nothing read yet.")).toBeVisible();

  await post(request, "CLM-1006/reads", {
    document: "policy_wording",
    section: 7,
  });
  await post(request, "CLM-1006/reads", {
    document: "claims_manual",
    section: 7,
  });
  await expect(reads.getByRole("listitem")).toHaveText([
    "Policy wording, section 7: Emergency Medical",
    "Claims manual, section 7: Interpretation notes",
  ]);
});

test("a claim that fails twice is left for a handler", async ({
  page,
  request,
}) => {
  await page.goto("/#/claims/CLM-1008");
  for (const reason of [
    "APITimeoutError: Request timed out.",
    "Provider error",
  ]) {
    await post(request, "CLM-1008/start");
    await post(request, "CLM-1008/release", { reason });
  }
  await expect(page.locator(".title .chip")).toHaveText("Left for a handler");
  const steps = page.getByRole("region", { name: "The agent's steps" });
  await expect(steps.getByRole("listitem")).toHaveText([
    "Attempt 1 failed: APITimeoutError: Request timed out. Back in the queue.",
    "Attempt 2 failed: Provider error. Left for a handler.",
  ]);
  await expect(
    page.getByText(
      "The agent could not decide this claim, so it is left for a handler.",
    ),
  ).toBeVisible();

  await page.getByRole("link", { name: "Queue" }).click();
  await expect(
    page.getByRole("row").filter({ hasText: "CLM-1008" }),
  ).toContainText("Left for a handler");
});

test("a handler signs off a payout over the limit", async ({
  page,
  request,
}) => {
  await post(request, "CLM-1002/start");
  await post(request, "CLM-1002/decision", decision("approve", 1150));
  await page.goto("/#/claims/CLM-1002");
  await expect(page.locator(".title .chip")).toHaveText("Waiting for sign-off");

  const payment = await post(request, "CLM-1002/payment", { amount: 1150 });
  expect(payment.status()).toBe(403);

  const panel = page.getByRole("region", { name: "Decision" });
  await panel
    .getByRole("combobox", { name: "Handler" })
    .selectOption({ label: "Dana Whitfield" });
  await panel
    .getByRole("button", { name: "Sign off and pay $1,150.00" })
    .click();
  await expect(page.locator(".title .chip")).toHaveText("Decided");
  await expect(panel.getByText(/^Paid \$1,150\.00 on /)).toBeVisible();
  await expect(
    panel.getByText(/^Signed off by Dana Whitfield on /),
  ).toBeVisible();

  await page.getByRole("link", { name: "Queue" }).click();
  await expect(
    page.getByRole("row").filter({ hasText: "CLM-1002" }),
  ).toContainText("Decided");
});
