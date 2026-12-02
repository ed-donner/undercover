import { expect } from "@playwright/test";
import { test } from "./pilot";

test("the dashboard opens the 25 waiting claims through the healthy backend", async ({
  page,
  request,
}) => {
  const health = await request.get("/api/health");
  await expect(health).toBeOK();
  await page.goto("/");
  await expect(
    page.getByRole("heading", { name: "Claims queue" }),
  ).toBeVisible();
  await expect(page.getByRole("row")).toHaveCount(26);
  await expect(page.getByRole("row", { name: /CLM-1001/ })).toContainText(
    "Waiting",
  );
});
