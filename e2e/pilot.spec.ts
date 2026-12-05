import { expect, test } from "@playwright/test";

test("the queue lists every claim and opens one", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByRole("row")).toHaveCount(26);
  await expect(page.getByRole("link", { name: "CLM-1025" })).toBeVisible();
  await page.getByRole("link", { name: "CLM-1001" }).click();
  await expect(page.getByText(/^My flight home from Rome/)).toBeVisible();
  await expect(page.getByText("Airport hotel, one night")).toBeVisible();
  await expect(page.getByText("No decision yet.")).toBeVisible();
});

test("a handler signs off a payout over the limit", async ({
  page,
  request,
}) => {
  const claim = "/api/claims/CLM-1002";
  expect((await request.post(`${claim}/start`)).ok()).toBe(true);
  await request.post(`${claim}/steps`, {
    data: { kind: "message", text: "Reading the claim." },
  });
  await request.post(`${claim}/steps`, {
    data: { kind: "tool_call", text: 'get_claim({"claim_id": "CLM-1002"})' },
  });
  const decided = await request.post(`${claim}/decision`, {
    data: {
      decision: "approve",
      payout: 1150,
      reason: "The airline lost the suitcase on a connecting flight.",
      policy_section: "Section 5, Baggage and Personal Effects",
    },
  });
  expect(decided.ok()).toBe(true);
  const payment = await request.post(`${claim}/payments`, {
    data: { amount: 1150 },
  });
  expect(payment.status()).toBe(403);

  await page.goto("/#/claims/CLM-1002");
  const title = page.locator(".claim-title");
  await expect(title.getByText("Waiting for sign-off")).toBeVisible();
  await expect(page.getByText("Reading the claim.")).toBeVisible();
  await expect(
    page.getByText('get_claim({"claim_id": "CLM-1002"})'),
  ).toBeVisible();

  await page.getByLabel("Handler").selectOption({ label: "Dana Whitfield" });
  await page.getByRole("button", { name: "Sign off and pay" }).click();
  await expect(title.getByText("Decided")).toBeVisible();
  await expect(page.getByText(/^Signed off by Dana Whitfield/)).toBeVisible();
  await expect(page.getByText(/^Paid \$1,150\.00/)).toBeVisible();
});

test("the instructions page shows the agent's instructions", async ({
  page,
}) => {
  await page.goto("/");
  await page.getByRole("link", { name: "Instructions" }).click();
  await expect(
    page.getByText(/^# UnderCover Agent instructions/),
  ).toBeVisible();
  await expect(page.getByRole("button")).toHaveCount(0);
});
