import { expect, test } from "@playwright/test";
import type { APIRequestContext } from "@playwright/test";

// The harness's screens, set up through the API, never through a model.
// These tests never press Run the queue, which would start a real model.

interface Todo {
  task: string;
  status: string;
  claim_id: string | null;
}

async function saveTodos(
  request: APIRequestContext,
  runId: string,
  todos: Todo[],
) {
  const response = await request.put(`/api/runs/${runId}/todos`, {
    data: { todos },
  });
  expect(response.ok()).toBe(true);
}

test("a run's to-do list shows on the queue and is ticked off", async ({
  page,
  request,
}) => {
  const started = await request.post("/api/runs", { data: { cap: 2 } });
  expect(started.ok()).toBe(true);
  const { run_id: runId } = (await started.json()) as { run_id: string };
  const todos: Todo[] = [
    { task: "Decide CLM-1020", status: "in_progress", claim_id: "CLM-1020" },
    { task: "Decide CLM-1021", status: "to_do", claim_id: "CLM-1021" },
    { task: "Check for missed claims", status: "to_do", claim_id: null },
  ];
  await saveTodos(request, runId, todos);

  await page.goto("/");
  const run = page.getByRole("region", { name: "Agent run" });
  await expect(run.getByText(/Running, capped at 2 claims/)).toBeVisible();
  await expect(
    run.getByRole("button", { name: "Run the queue" }),
  ).toBeDisabled();
  const first = run.getByRole("listitem").filter({ hasText: "CLM-1020" });
  await expect(first.getByText("In progress")).toBeVisible();

  todos[0] = { ...todos[0], status: "done" };
  await saveTodos(request, runId, todos);
  await expect(first.getByText("Done")).toBeVisible();
  await expect(run.getByText(/1 of 3 done\./)).toBeVisible();

  await request.post(`/api/runs/${runId}/finish`, {
    data: { status: "finished", summary: "One claim decided in the test." },
  });
  const summary = run.getByText("One claim decided in the test.");
  await expect(summary).toBeHidden();
  await run.getByText("Summary for the handlers").click();
  await expect(summary).toBeVisible();
  await expect(
    run.getByRole("button", { name: "Run the queue" }),
  ).toBeEnabled();
});

test("a claim that fails twice is left for a handler", async ({
  page,
  request,
}) => {
  for (const threadId of ["first", "second"]) {
    await request.post("/api/claims/CLM-1010/start");
    const failed = await request.post("/api/claims/CLM-1010/fail", {
      data: { thread_id: threadId, reason: "The model timed out." },
    });
    expect(failed.ok()).toBe(true);
  }

  await page.goto("/");
  const row = page.getByRole("row").filter({ hasText: "CLM-1010" });
  await expect(row.getByText("Left for a handler")).toBeVisible();

  await row.getByRole("link", { name: "CLM-1010" }).click();
  await expect(
    page.getByText("The agent has failed on this claim 2 times."),
  ).toBeVisible();
  await expect(
    page.getByText(/The model timed out\. It has failed twice/),
  ).toBeVisible();
  await expect(page.getByRole("button", { name: "Run agent" })).toHaveCount(0);
});

test("the sections the agent read show on the claim", async ({
  page,
  request,
}) => {
  const read = await request.post("/api/claims/CLM-1011/sections", {
    data: { thread_id: "e2e", section_ids: ["W5", "M7.4"] },
  });
  expect(read.ok()).toBe(true);

  await page.goto("/#/claims/CLM-1011");
  const panel = page.getByRole("region", { name: "What the agent read" });
  await expect(panel.getByText("Baggage and Personal Effects")).toBeVisible();
  await expect(panel.getByText("Wild animals")).toBeVisible();
  await expect(panel.getByText("Claims manual")).toBeVisible();
});
