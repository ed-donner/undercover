import { expect, test } from "@playwright/test";

test.describe.configure({ mode: "serial" });

test("the queue shows the run's to-do list and its summary", async ({
  page,
  request,
}) => {
  const run = (await (
    await request.post("/api/runs", { data: { cap: 2 } })
  ).json()) as { run_id: number };
  await request.post(`/api/runs/${String(run.run_id)}/todos`, {
    data: {
      todos: [
        { content: "CLM-1010 medical", status: "done" },
        { content: "CLM-1011 baggage", status: "to_do" },
      ],
    },
  });
  await page.goto("/");
  await expect(page.getByText("Current run")).toBeVisible();
  await expect(page.getByText("CLM-1010 medical")).toBeVisible();
  await expect(page.getByText("To do", { exact: true })).toBeVisible();

  await request.post(`/api/runs/${String(run.run_id)}/finish`, {
    data: { summary: "Two claims worked, none left for a handler." },
  });
  await expect(
    page.getByText("Two claims worked, none left for a handler."),
  ).toBeVisible();
  await expect(page.getByText("Last run")).toBeVisible();
});

test("a claim shows the sections the agent read", async ({ page, request }) => {
  const claim = "/api/claims/CLM-1013";
  await request.post(`${claim}/start`);
  await request.post(`${claim}/steps`, {
    data: { kind: "read", text: "Claims manual, 10. Meals without receipts" },
  });
  await page.goto("/#/claims/CLM-1013");
  await expect(page.getByText("Sections read")).toBeVisible();
  await expect(
    page.getByText("Claims manual, 10. Meals without receipts", {
      exact: true,
    }),
  ).toBeVisible();
});

test("a claim that failed twice is left for a handler", async ({
  page,
  request,
}) => {
  const claim = "/api/claims/CLM-1014";
  for (const reason of ["model timed out", "provider unavailable"]) {
    await request.post(`${claim}/start`);
    await request.post(`${claim}/release`, { data: { reason } });
  }
  await page.goto("/");
  await expect(page.getByText("Needs a handler")).toBeVisible();
  await page.goto("/#/claims/CLM-1014");
  await expect(
    page.getByText("Attempt 2 failed: provider unavailable"),
  ).toBeVisible();
});
