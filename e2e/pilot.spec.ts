import { expect, test } from "@playwright/test";
import type { APIRequestContext } from "@playwright/test";

// Each test works on its own claim, and decisions are set up through the API,
// never through a model.

async function decide(
  request: APIRequestContext,
  claimId: string,
  decision: string,
  payout: number,
) {
  await request.post(`/api/claims/${claimId}/start`);
  const response = await request.post(`/api/claims/${claimId}/decision`, {
    data: {
      decision,
      payout,
      calculation: `Recorded by the end-to-end test: $${payout.toFixed(2)}`,
      reason: `A ${decision} recorded by the end-to-end test.`,
      policy_section: "Section 5, Baggage and Personal Effects",
    },
  });
  expect(response.ok()).toBe(true);
}

test("the queue lists every claim and opens one in full", async ({ page }) => {
  await page.goto("/");
  await expect(
    page.getByRole("heading", { name: "Claims queue" }),
  ).toBeVisible();
  await expect(page.getByRole("row")).toHaveCount(26);
  await page.getByRole("link", { name: "CLM-1001" }).click();
  await expect(page).toHaveURL(/#\/claims\/CLM-1001$/);
  await expect(page.getByText(/My flight home from Rome/)).toBeVisible();
  await expect(page.getByText("UnderCover Premium")).toBeVisible();
});

test("a decline shows with its reason and in the queue", async ({
  page,
  request,
}) => {
  await decide(request, "CLM-1002", "decline", 0);

  await page.goto("/#/claims/CLM-1002");
  const decision = page.getByRole("region", { name: "Decision" });
  await expect(decision.getByText("Declined")).toBeVisible();
  await expect(
    decision.getByText("A decline recorded by the end-to-end test."),
  ).toBeVisible();
  await expect(
    decision.getByText("Section 5, Baggage and Personal Effects"),
  ).toBeVisible();
  await expect(decision.getByText("No payment")).toBeVisible();

  await page.goto("/");
  const row = page.getByRole("row").filter({ hasText: "CLM-1002" });
  await expect(row.getByText("Decided")).toBeVisible();
  await expect(row.getByText("Declined")).toBeVisible();
});

test("a payout over $1,000 is held until a handler signs off", async ({
  page,
  request,
}) => {
  await decide(request, "CLM-1003", "approve", 2400);
  const payment = await request.post("/api/claims/CLM-1003/pay", {
    data: { amount: 2400 },
  });
  expect(payment.status()).toBe(409);

  await page.goto("/#/claims/CLM-1003");
  const decision = page.getByRole("region", { name: "Decision" });
  await expect(
    decision.getByText("Held for a handler's sign-off"),
  ).toBeVisible();
  await expect(decision.getByText("Waiting for sign-off.")).toBeVisible();

  await decision
    .getByLabel("Handler")
    .selectOption({ label: "Dana Whitfield" });
  await decision
    .getByRole("button", { name: "Sign off and pay $2,400.00" })
    .click();
  await expect(decision.getByText(/^Paid \$2,400\.00 on/)).toBeVisible();
  await expect(page.getByText("Decided", { exact: true })).toBeVisible();
});

test("the agent's instructions are shown read only", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("link", { name: "Agent instructions" }).click();
  for (const name of ["Running the queue", "Working a claim"]) {
    await expect(
      page
        .getByRole("region", { name })
        .getByText(/^You are the UnderCover Agent/),
    ).toBeVisible();
  }
  await expect(
    page
      .getByRole("region", { name: "Choosing the sections" })
      .getByText(/^You are Sherlock Holmes/),
  ).toBeVisible();
  await expect(page.getByRole("textbox")).toHaveCount(0);
});
