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

test("the queue page follows the agent's run", async ({ page, request }) => {
  await page.goto("/");
  const panel = page.getByRole("region", { name: "The agent's run" });
  const run = (await (
    await request.post("/api/runs", { data: { max_claims: 2 } })
  ).json()) as { run_id: number };
  await expect(panel.getByText("No to-do list yet.")).toBeVisible();

  const todos = (first: string, second: string) => ({
    todos: [
      { content: "CLM-1013 Seven hour delay", status: first },
      { content: "CLM-1023 Short delay", status: second },
    ],
  });
  const update = (first: string, second: string) =>
    request.put(`/api/runs/${String(run.run_id)}/todos`, {
      data: todos(first, second),
    });
  const items = panel.getByRole("listitem");

  await update("in_progress", "to_do");
  await expect(items).toHaveText([
    "In progressCLM-1013 Seven hour delay",
    "To doCLM-1023 Short delay",
  ]);
  await update("done", "in_progress");
  await expect(items).toHaveText([
    "DoneCLM-1013 Seven hour delay",
    "In progressCLM-1023 Short delay",
  ]);
  await expect(panel.getByText(/1 of 2 done$/)).toBeVisible();

  await update("done", "done");
  await request.post(`/api/runs/${String(run.run_id)}/finish`, {
    data: { summary: "Two claims worked and decided." },
  });
  await expect(panel.getByText("Two claims worked and decided.")).toBeVisible();
  await expect(panel.getByText(/^Finished .*2 of 2 done$/)).toBeVisible();
});
