import { expect, test } from "@playwright/test";

test("the agent's instructions can be read but not changed", async ({
  page,
}) => {
  await page.goto("/");
  await page.getByRole("link", { name: "Instructions" }).click();
  await expect(
    page.getByRole("heading", { name: "The agent's instructions" }),
  ).toBeVisible();
  const queue = page.getByRole("region", { name: "Running the queue" });
  await expect(queue.getByText(/one claim at a time/i)).toBeVisible();
  const claim = page.getByRole("region", { name: "Working a claim" });
  await expect(claim.getByText(/You are the UnderCover Agent\./)).toBeVisible();
  await expect(page.getByRole("main").getByRole("textbox")).toHaveCount(0);
  await expect(page.getByRole("main").getByRole("button")).toHaveCount(0);
});
