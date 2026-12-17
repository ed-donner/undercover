import { expect, test, type APIRequestContext } from "@playwright/test";

// Each test plays the agent's part through the API on a claim of its own.

async function start(request: APIRequestContext, claimId: string) {
  const response = await request.post(`/api/claims/${claimId}/start`, {
    data: { thread_id: "e2e-thread" },
  });
  expect(response.ok()).toBe(true);
}

async function addStep(
  request: APIRequestContext,
  claimId: string,
  kind: string,
  name: string,
  content: string,
) {
  const response = await request.post(`/api/claims/${claimId}/steps`, {
    data: { thread_id: "e2e-thread", kind, name, content },
  });
  expect(response.ok()).toBe(true);
}

async function decide(
  request: APIRequestContext,
  claimId: string,
  decision: string,
  payout: number,
) {
  const response = await request.post(`/api/claims/${claimId}/decision`, {
    data: {
      decision,
      payout,
      reason: `The e2e agent decided to ${decision} this claim.`,
      policy_section: "5. Baggage and Personal Effects",
    },
  });
  expect(response.ok()).toBe(true);
}

test("a decided claim shows the decision, its reasons and the steps", async ({
  page,
  request,
}) => {
  await start(request, "CLM-1009");
  await addStep(request, "CLM-1009", "tool_call", "get_claim", "{}");
  await addStep(request, "CLM-1009", "tool_result", "get_claim", "{}");
  await decide(request, "CLM-1009", "decline", 0);
  await addStep(request, "CLM-1009", "reply", "agent", "Declined.");

  await page.goto("/claims/CLM-1009");
  const decision = page.getByRole("region", { name: "The agent's decision" });
  await expect(decision.getByText("Declined")).toBeVisible();
  await expect(
    decision.getByText("The e2e agent decided to decline this claim."),
  ).toBeVisible();
  await expect(
    decision.getByText("Policy section: 5. Baggage and Personal Effects"),
  ).toBeVisible();
  await expect(
    page.getByRole("list", { name: "Steps" }).locator(".step-title"),
  ).toHaveText([
    "Started work",
    "Reading the claim",
    "Read the claim",
    "The agent says",
  ]);
  await expect(
    page.getByText("Camera snatched on the Barcelona metro"),
  ).toBeVisible();
});

test("the steps of a claim in progress appear as they happen", async ({
  page,
  request,
}) => {
  await start(request, "CLM-1010");
  await page.goto("/claims/CLM-1010");
  await expect(
    page.getByText("The agent is working on this claim."),
  ).toBeVisible();
  const steps = page
    .getByRole("list", { name: "Steps" })
    .locator(".step-title");
  await expect(steps).toHaveText(["Started work"]);

  await addStep(request, "CLM-1010", "tool_call", "get_policy_wording", "{}");
  await expect(steps).toHaveText([
    "Started work",
    "Reading the policy wording",
  ]);
});

test("a payout over $1,000 waits for a handler's sign-off", async ({
  page,
  request,
}) => {
  await start(request, "CLM-1011");
  await decide(request, "CLM-1011", "approve", 1250);
  const payment = await request.post("/api/claims/CLM-1011/payment", {
    data: { amount: 1250 },
  });
  expect(payment.status()).toBe(403);

  await page.goto("/claims/CLM-1011");
  await expect(page.getByText("Waiting for sign-off").first()).toBeVisible();
  await expect(page.getByText(/Payment waiting for sign-off/)).toBeVisible();
  await page.getByLabel("Handler").selectOption({ label: "Dana Whitfield" });
  await page
    .getByRole("button", { name: "Sign off and pay $1,250.00" })
    .click();
  await expect(page.getByText(/signed off by Dana Whitfield/)).toBeVisible();

  await page.getByRole("link", { name: "Back to the queue" }).click();
  const row = page.getByRole("row", { name: /CLM-1011/ });
  await expect(row.getByText("Decided")).toBeVisible();
  await expect(row.getByText("Approved")).toBeVisible();
});
