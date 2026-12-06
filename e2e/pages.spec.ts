import { expect, test } from "@playwright/test";

test("the queue lists every claim, waiting", async ({ page }) => {
  await page.goto("/");
  await expect(page.locator("table.queue tbody tr")).toHaveCount(25);
  const first = page.locator("table.queue tbody tr").first();
  await expect(first).toContainText("CLM-1001");
  await expect(first).toContainText("Maya Patel");
  await expect(first).toContainText("$420.00");
  await expect(first.getByText("Waiting")).toBeVisible();
});

test("a claim opens from the queue with its story", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("link", { name: "CLM-1001" }).click();
  await expect(page).toHaveURL("/claims/CLM-1001");
  await expect(page.getByText(/My flight home from Rome/)).toBeVisible();
  await expect(page.getByText("UnderCover Premium")).toBeVisible();
  await expect(page.getByText("CLM-0412")).toBeVisible();
});

test("the instructions are shown, read only", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("link", { name: "Agent instructions" }).click();
  await expect(
    page.getByRole("heading", { name: "The UnderCover Agent" }),
  ).toBeVisible();
  await expect(
    page.getByRole("heading", { name: "How to work a claim" }),
  ).toBeVisible();
  await expect(page.getByRole("textbox")).toHaveCount(0);
  await expect(page.getByRole("button")).toHaveCount(0);
});

test("an unknown claim is not found", async ({ page }) => {
  await page.goto("/claims/CLM-9999");
  await expect(
    page.getByRole("heading", { name: "Claim not found" }),
  ).toBeVisible();
});
