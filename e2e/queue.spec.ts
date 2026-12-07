import { expect, test } from "@playwright/test";
import type { ClaimSummary } from "../dashboard/src/api";

test("the queue shows every claim in order, with the counts by status", async ({
  page,
  request,
}) => {
  await page.goto("/");
  const rows = page.getByRole("row");
  await expect(rows).toHaveCount(26);
  await expect(rows.nth(1)).toContainText("CLM-1001");
  await expect(rows.nth(25)).toContainText("CLM-1025");

  const claims = (await (
    await request.get("/api/claims")
  ).json()) as ClaimSummary[];
  const count = (status: string) =>
    claims.filter((c) => c.status === status).length;
  await expect(
    page.getByRole("list", { name: "Claims by status" }).getByRole("listitem"),
  ).toHaveText([
    `Waiting ${String(count("waiting"))}`,
    `In progress ${String(count("in_progress"))}`,
    `Waiting for sign-off ${String(count("waiting_for_sign_off"))}`,
    `Decided ${String(count("decided"))}`,
  ]);
});

test("a claim's status changes on the queue without a reload", async ({
  page,
  request,
}) => {
  await page.goto("/");
  const row = page.getByRole("row").filter({ hasText: "CLM-1025" });
  await expect(row).toContainText("Waiting");
  await request.post("/api/claims/CLM-1025/start");
  await expect(row).toContainText("In progress");
});
