import { expect, test } from "@playwright/test";

test("the queue lists every claim with where it stands", async ({ page }) => {
  await page.goto("/");
  await expect(
    page.getByRole("heading", { name: "Claims queue" }),
  ).toBeVisible();
  const rows = page.locator("tbody tr");
  await expect(rows).toHaveCount(25);
  await expect(rows.first()).toContainText("CLM-1001");
  await expect(rows.last()).toContainText("CLM-1025");
  await expect(rows.last()).toContainText("Waiting");

  const tiles = page.getByLabel("Claims by status");
  const counts = await tiles.locator(".tile-count").allTextContents();
  expect(counts.map(Number).reduce((a, b) => a + b, 0)).toBe(25);
});

test("the instructions are read only", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("link", { name: "Agent instructions" }).click();
  await expect(page.getByText("You are the UnderCover Agent.")).toBeVisible();
  await expect(page.getByRole("textbox")).toHaveCount(0);
});
