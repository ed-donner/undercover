import { expect, test } from "@playwright/test";

test("the queue shows every claim in order, with a count of each state", async ({
  page,
}) => {
  await page.goto("/");
  await expect(
    page.getByRole("heading", { name: "Claims queue" }),
  ).toBeVisible();
  const links = page.getByRole("link", { name: /^CLM-/ });
  await expect(links).toHaveCount(25);
  await expect(links.first()).toHaveText("CLM-1001");
  await expect(links.last()).toHaveText("CLM-1025");
  // Other tests decide some claims, so the counts are checked by their total.
  const counts = await page.getByLabel(/: count$/).allTextContents();
  expect(counts.map(Number).reduce((a, b) => a + b, 0)).toBe(25);
});

test("a claim in the queue opens its own page", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("link", { name: "CLM-1001" }).click();
  await expect(page).toHaveURL("/claims/CLM-1001");
});

test("the instructions page shows the agent's instructions", async ({
  page,
}) => {
  await page.goto("/");
  await page.getByRole("link", { name: "Instructions" }).click();
  await expect(
    page.getByRole("heading", { name: "Agent instructions" }),
  ).toBeVisible();
  await expect(page.getByText("You are the UnderCover Agent.")).toBeVisible();
  await expect(page.getByText(/Read only/)).toBeVisible();
});
