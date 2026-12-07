import { expect, test } from "@playwright/test";

test("a claim's page shows the claim in full, with its policy and history", async ({
  page,
}) => {
  await page.goto("/claims/CLM-1001");
  await expect(
    page.getByText(/My flight home from Rome on June 18/),
  ).toBeVisible();
  const items = page.getByRole("table").first();
  await expect(items.getByRole("row")).toHaveCount(5);
  await expect(items.getByRole("row").last()).toContainText("$420.00");
  await expect(page.locator(".documents li")).toHaveCount(4);
  await expect(
    page.getByRole("heading", { name: "Policy POL-2001" }),
  ).toBeVisible();
  await expect(page.getByText("Premium")).toBeVisible();
  await expect(page.getByText("CLM-0412")).toBeVisible();
});

test("the agent's steps appear as it works, without a reload", async ({
  page,
  request,
}) => {
  await page.goto("/claims/CLM-1013");
  await expect(
    page.getByText("The agent hasn't worked this claim yet."),
  ).toBeVisible();

  const steps = page.getByRole("list", { name: "Steps" }).getByRole("listitem");
  const add = (kind: string, title: string, detail: string) =>
    request.post("/api/claims/CLM-1013/steps", {
      data: { thread_id: "e2e", kind, title, detail },
    });

  await add("tool_call", "get_claim", '{"claim_id": "CLM-1013"}');
  await expect(steps).toHaveCount(1);
  await expect(steps.first()).toContainText("Read the claim");

  await add("message", "Agent", "The delay is under the waiting period.");
  await expect(steps).toHaveCount(2);
  await expect(steps.last()).toContainText(
    "The delay is under the waiting period.",
  );
});

test("a handler signs off a payout over $1,000 that the backend blocked", async ({
  page,
  request,
}) => {
  await request.post("/api/claims/CLM-1003/start");
  await request.post("/api/claims/CLM-1003/decision", {
    data: {
      decision: "approve",
      payout: 1500,
      reason: "The treatment was necessary and covered.",
      policy_section: "Section 7, Emergency Medical",
    },
  });
  const payment = await request.post("/api/claims/CLM-1003/payment", {
    data: { amount: 1500 },
  });
  expect(payment.status()).toBe(403);

  await page.goto("/claims/CLM-1003");
  await expect(page.locator(".claim-heading")).toContainText(
    "Waiting for sign-off",
  );
  await expect(page.getByText(/The payment is blocked/)).toBeVisible();

  await page.getByLabel("Handler").selectOption({ label: "Dana Whitfield" });
  await page.getByRole("button", { name: "Sign off and pay" }).click();

  await expect(page.locator(".claim-heading")).toContainText("Decided");
  await expect(page.getByText(/^Paid \$1,500\.00 on/)).toBeVisible();
  await expect(page.getByText(/Signed off by Dana Whitfield/)).toBeVisible();
});
