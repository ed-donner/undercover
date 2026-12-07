import { expect, test } from "@playwright/test";

test("a handler finds a claim waiting for sign-off, signs it off and sees the queue update", async ({
  page,
  request,
}) => {
  // Act as the agent: approve CLM-1016 over the limit and try to pay it.
  await request.post("/api/claims/CLM-1016/start");
  await request.post("/api/claims/CLM-1016/decision", {
    data: {
      decision: "approve",
      payout: 1200,
      reason: "The hospital admission was necessary and covered.",
      policy_section: "Section 7, Emergency Medical",
    },
  });
  const payment = await request.post("/api/claims/CLM-1016/payment", {
    data: { amount: 1200 },
  });
  expect(payment.status()).toBe(403);

  await page.goto("/");
  const counts = page.getByRole("list", { name: "Claims by status" });
  const count = async (label: string) => {
    const text = await counts
      .getByRole("listitem")
      .filter({ hasText: new RegExp(`^${label} \\d+$`) })
      .textContent();
    return Number(text?.split(" ").pop());
  };
  const signOffBefore = await count("Waiting for sign-off");
  const decidedBefore = await count("Decided");
  expect(signOffBefore).toBeGreaterThan(0);

  const row = page.getByRole("row").filter({ hasText: "CLM-1016" });
  await expect(row).toContainText("Waiting for sign-off");
  await row.getByRole("link", { name: "CLM-1016" }).click();
  await expect(page).toHaveURL("/claims/CLM-1016");

  await page.getByLabel("Handler").selectOption({ label: "Marcus Oyelaran" });
  await page.getByRole("button", { name: "Sign off and pay" }).click();
  await expect(page.getByText(/^Paid \$1,200\.00 on/)).toBeVisible();

  await page.getByRole("link", { name: "Back to the queue" }).click();
  await expect(row).toContainText("Decided");
  await expect(row).toContainText("$1,200.00");
  await expect(
    counts.getByRole("listitem").filter({ hasText: /^Decided \d+$/ }),
  ).toHaveText(`Decided ${String(decidedBefore + 1)}`);
  await expect(
    counts
      .getByRole("listitem")
      .filter({ hasText: /^Waiting for sign-off \d+$/ }),
  ).toHaveText(`Waiting for sign-off ${String(signOffBefore - 1)}`);
});
