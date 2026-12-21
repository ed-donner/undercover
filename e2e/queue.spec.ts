import { expect, test } from "@playwright/test";

test("the queue lists every claim in order", async ({ page }) => {
  await page.goto("/");
  const rows = page.getByRole("table").getByRole("row");
  await expect(rows).toHaveCount(26);
  await expect(rows.nth(1)).toContainText("CLM-1001");
  await expect(rows.nth(25)).toContainText("CLM-1025");

  // Read the count and the rows together, as other tests change claims meanwhile.
  const waiting = await page.getByRole("main").evaluate((main) => ({
    count: main.querySelector(".counts .status-waiting + .number")?.textContent,
    rows: String(main.querySelectorAll("tbody .status-waiting").length),
  }));
  expect(waiting.count).toBe(waiting.rows);
});

test("a claim opens from the queue", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("link", { name: "CLM-1001" }).click();
  await expect(page).toHaveURL(/#\/claims\/CLM-1001$/);
});

test("a claim the agent starts shows as in progress without a reload", async ({
  page,
  request,
}) => {
  await page.goto("/");
  const row = page.getByRole("row").filter({ hasText: "CLM-1010" });
  await expect(row).toContainText("Waiting");
  expect((await request.post("/api/claims/CLM-1010/start")).ok()).toBe(true);
  await expect(row).toContainText("In progress");
});
