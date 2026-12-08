import { expect, test, type APIRequestContext } from "@playwright/test";

async function decide(
  request: APIRequestContext,
  claimId: string,
  decision: string,
  payout: number,
) {
  const run = await request.post("/api/runs", { data: { cap: 1 } });
  const { run_id } = (await run.json()) as { run_id: number };
  await request.post(`/api/claims/${claimId}/start`, { data: { run_id } });
  const response = await request.post(`/api/claims/${claimId}/decision`, {
    data: {
      decision,
      payout,
      reason: `The handler test ${decision}s this claim.`,
      policy_section: "5. Baggage and Personal Effects",
    },
  });
  expect(response.ok()).toBe(true);
}

test("the queue shows every claim waiting", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByRole("row")).toHaveCount(26);
  const counts = page.getByRole("list", { name: "Claims by state" });
  await expect(counts.getByText("25")).toBeVisible();
  await expect(page.getByRole("link", { name: "CLM-1001" })).toBeVisible();
});

test("a claim page shows the claim in full", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("link", { name: "CLM-1001" }).click();
  await expect(page.getByText(/My flight home from Rome/)).toBeVisible();
  await expect(page.getByText("Airport hotel, one night")).toBeVisible();
  await expect(page.getByText("Hotel receipt")).toBeVisible();
  await expect(page.getByText("UnderCover Premium")).toBeVisible();
  await expect(page.getByText("No decision yet.")).toBeVisible();
});

test("the instructions page shows the agent's instructions", async ({
  page,
}) => {
  await page.goto("/");
  await page.getByRole("link", { name: "Instructions" }).click();
  await expect(page.getByText("# UnderCover queue instructions")).toBeVisible();
  await expect(page.getByText("# UnderCover Agent instructions")).toBeVisible();
});

test("a decided claim shows its decision and reason", async ({
  page,
  request,
}) => {
  await decide(request, "CLM-1002", "decline", 0);
  await page.goto("/claims/CLM-1002");
  await expect(page.getByText("Decline $0.00")).toBeVisible();
  await expect(
    page.getByText("The handler test declines this claim."),
  ).toBeVisible();
  await expect(
    page.getByText("Policy section: 5. Baggage and Personal Effects"),
  ).toBeVisible();
});

test("a payout over $1,000 waits for sign-off", async ({ page, request }) => {
  await decide(request, "CLM-1011", "approve", 1250);
  const refused = await request.post("/api/claims/CLM-1011/pay", {
    data: { amount: 1250 },
  });
  expect(refused.status()).toBe(409);

  await page.goto("/claims/CLM-1011");
  await expect(
    page.getByRole("heading", { level: 1 }).getByText("Waiting for sign-off"),
  ).toBeVisible();
  await page.getByRole("combobox").selectOption({ label: "Priya Raman" });
  await page.getByRole("button", { name: "Sign off" }).click();
  await expect(page.getByText(/after sign-off by Priya Raman/)).toBeVisible();

  await page.getByRole("link", { name: "Back to the queue" }).click();
  const row = page.getByRole("row").filter({ hasText: "CLM-1011" });
  await expect(row.getByText("Decided")).toBeVisible();
  await expect(row.getByText("$1,250.00")).toBeVisible();
});
