import { expect, test } from "@playwright/test";

test.describe.configure({ mode: "serial" });

test("the queue lists 25 waiting claims", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByRole("row")).toHaveCount(26);
  await expect(page.getByText("Waiting", { exact: true })).toHaveCount(25);
});

test("a claim opens in full", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("link", { name: "CLM-1001" }).click();
  await expect(page.getByRole("heading", { name: "CLM-1001" })).toBeVisible();
  await expect(page.getByText("My flight home from Rome")).toBeVisible();
  await expect(page.getByText("No steps yet.")).toBeVisible();
  await expect(page.getByText("Maya Patel, customer since")).toBeVisible();
});

test("a payout over the limit waits for a handler's sign-off", async ({
  page,
  request,
}) => {
  const claim = "/api/claims/CLM-1003";
  await request.post(`${claim}/start`);
  await request.post(`${claim}/decision`, {
    data: {
      decision: "approve",
      payout: 3750,
      explanation: "The wording covers the treatment.",
      policy_section: "Section 7, Emergency Medical",
    },
  });
  const early = await request.post(`${claim}/payment`, {
    data: { amount: 3750 },
  });
  expect(early.status()).toBe(409);

  await page.goto("/#/claims/CLM-1003");
  await expect(page.getByText("Waiting for sign-off").first()).toBeVisible();
  await page.getByLabel("Handler").selectOption({ label: "Priya Raman" });
  await page.getByRole("button", { name: /Sign off and pay/ }).click();
  await expect(page.getByText("Paid $3,750.00.")).toBeVisible();
  await expect(page.getByText("Decided").first()).toBeVisible();
});

test("the instructions page is read only", async ({ page }) => {
  await page.goto("/#/instructions");
  await expect(page.getByText("Running the queue").first()).toBeVisible();
  await expect(page.getByText("Working a claim").first()).toBeVisible();
  await expect(page.locator("textarea, input, button")).toHaveCount(0);
});
