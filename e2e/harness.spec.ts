import { expect, test, type APIRequestContext } from "@playwright/test";

async function startRun(request: APIRequestContext, cap: number) {
  const run = await request.post("/api/runs", { data: { cap } });
  return ((await run.json()) as { run_id: number }).run_id;
}

const todo = (claimId: string, status: string) => ({
  claim_id: claimId,
  text: `${claimId}: planned by the test`,
  status,
});

test("the queue page shows the run's to-do list and summary", async ({
  page,
  request,
}) => {
  const runId = await startRun(request, 2);
  await request.post(`/api/runs/${String(runId)}/todos`, {
    data: {
      todos: [todo("CLM-1001", "in_progress"), todo("CLM-1003", "to_do")],
    },
  });
  await page.goto("/");
  const list = page.getByRole("list", { name: "To-do list" });
  await expect(list.getByRole("listitem")).toHaveText([
    "In progressCLM-1001: planned by the test",
    "To doCLM-1003: planned by the test",
  ]);
  await expect(page.getByText(/Up to 2 claims/)).toBeVisible();

  await request.post(`/api/runs/${String(runId)}/todos`, {
    data: { todos: [todo("CLM-1001", "done"), todo("CLM-1003", "handler")] },
  });
  await request.post(`/api/runs/${String(runId)}/finish`, {
    data: { summary: "The test worked two claims." },
  });
  await expect(list.getByRole("listitem")).toHaveText([
    "DoneCLM-1001: planned by the test",
    "Left for a handlerCLM-1003: planned by the test",
  ]);
  await expect(page.getByText("The test worked two claims.")).toBeVisible();
});

test("a claim page lists the sections the agent read", async ({
  page,
  request,
}) => {
  const runId = await startRun(request, 1);
  const claim = "/api/claims/CLM-1004";
  await request.post(`${claim}/start`, { data: { run_id: runId } });
  for (const text of [
    "Policy wording: 4. Baggage Delay",
    "Claims manual: 7. Interpretation notes",
  ]) {
    await request.post(`${claim}/steps`, { data: { kind: "read", text } });
  }
  await request.post(`${claim}/failure`, {
    data: { error: "RuntimeError: Provider error" },
  });

  await page.goto("/claims/CLM-1004");
  const read = page
    .getByRole("heading", { name: "What the agent read" })
    .locator("..");
  await expect(read.getByRole("listitem")).toHaveText([
    "Policy wording: 4. Baggage Delay",
    "Claims manual: 7. Interpretation notes",
  ]);
  await expect(page.getByText("RuntimeError: Provider error")).toBeVisible();
});
