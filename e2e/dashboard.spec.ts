import { expect, test } from "@playwright/test";

test("displays queue, to-do list, sections read, instructions, and enforces sign-off", async ({
  page,
  request,
}) => {
  const errors: string[] = [];
  page.on("pageerror", (err) => {
    errors.push(err.message);
  });
  page.on("console", (msg) => {
    if (
      msg.type() === "error" &&
      msg.location().url.startsWith("http://localhost")
    ) {
      errors.push(msg.text());
    }
  });

  // Seed a queue run with a live to-do list
  const runRes = await request.post("http://127.0.0.1:8000/api/runs", {
    data: { cap: 5, target_claim_id: "" },
  });
  expect(runRes.ok()).toBe(true);
  const runData = (await runRes.json()) as { run_id: string };

  const todosRes = await request.put(
    `http://127.0.0.1:8000/api/runs/${runData.run_id}/todos`,
    {
      data: {
        todos: [
          {
            claim_id: "CLM-1001",
            title: "Work CLM-1001",
            status: "to_do",
            note: "",
          },
          {
            claim_id: "CLM-1003",
            title: "Work CLM-1003",
            status: "done",
            note: "approve $3,750.00",
          },
          {
            claim_id: "CLM-1005",
            title: "Work CLM-1005",
            status: "left_for_handler",
            note: "Model failed twice",
          },
        ],
      },
    },
  );
  expect(todosRes.ok()).toBe(true);

  const finishRes = await request.post(
    `http://127.0.0.1:8000/api/runs/${runData.run_id}/finish`,
    { data: { summary: "E2E harness summary." } },
  );
  expect(finishRes.ok()).toBe(true);

  // Prepare CLM-1003 in waiting_for_sign_off with a read step
  expect(
    (
      await request.post("http://127.0.0.1:8000/api/claims/CLM-1003/start")
    ).ok(),
  ).toBe(true);
  expect(
    (
      await request.post("http://127.0.0.1:8000/api/claims/CLM-1003/steps", {
        data: {
          step_type: "read",
          summary: "Read claims_manual section-7",
          detail: "7. Interpretation notes",
        },
      })
    ).ok(),
  ).toBe(true);
  expect(
    (
      await request.post("http://127.0.0.1:8000/api/claims/CLM-1003/decide", {
        data: {
          decision: "approve",
          payout: 3750,
          rationale:
            "Sudden emergency injury during covered trip with itemized bill.",
          policy_section: "Section 7",
        },
      })
    ).ok(),
  ).toBe(true);
  expect(
    (
      await request.post("http://127.0.0.1:8000/api/claims/CLM-1003/pay", {
        data: { amount: 3750 },
      })
    ).status(),
  ).toBe(403);

  // Prepare CLM-1005 as left_for_handler after two failures
  expect(
    (
      await request.post("http://127.0.0.1:8000/api/claims/CLM-1005/start")
    ).ok(),
  ).toBe(true);
  expect(
    (
      await request.post("http://127.0.0.1:8000/api/claims/CLM-1005/fail", {
        data: { reason: "Provider timeout" },
      })
    ).ok(),
  ).toBe(true);
  expect(
    (
      await request.post("http://127.0.0.1:8000/api/claims/CLM-1005/start")
    ).ok(),
  ).toBe(true);
  expect(
    (
      await request.post("http://127.0.0.1:8000/api/claims/CLM-1005/fail", {
        data: { reason: "Model failed twice" },
      })
    ).ok(),
  ).toBe(true);

  await page.goto("/");
  await expect(page.getByText("Backend: up")).toBeVisible();
  await expect(page.getByText("Claims queue (25)")).toBeVisible();
  await expect(page.getByText("E2E harness summary.")).toBeVisible();

  const queueRegion = page.getByRole("region", { name: "Claims queue" });
  await queueRegion.getByRole("button", { name: /CLM-1003/ }).click();
  await expect(
    page.getByRole("heading", {
      name: "Hospital visit abroad after a fall, fractured wrist",
    }),
  ).toBeVisible();
  await expect(
    page.getByText("Read claims_manual section-7 — 7. Interpretation notes"),
  ).toBeVisible();
  await expect(page.getByText("Blocked pending sign-off")).toBeVisible();
  await expect(page.getByText("Hospital itemized bill")).toBeVisible();
  await expect(page.getByText("Aiko Tanaka (CUS-3003)")).toBeVisible();

  await page.getByRole("button", { name: "Sign off and pay" }).click();
  await expect(page.getByText("Paid", { exact: true })).toBeVisible();
  await expect(page.getByText("Signed off by HND-01")).toBeVisible();

  await page
    .getByRole("button", { name: "Left for handler", exact: true })
    .click();
  await expect(page.getByText("Claims queue (1)")).toBeVisible();
  await queueRegion.getByRole("button", { name: /CLM-1005/ }).click();
  await expect(
    page.getByText(/Handler note: Model failed twice/),
  ).toBeVisible();

  await page.getByRole("button", { name: "Agent instructions" }).click();
  await expect(
    page.getByRole("heading", { name: "Queue instructions (read only)" }),
  ).toBeVisible();
  await expect(
    page.getByRole("heading", {
      name: "Claim handler instructions (read only)",
    }),
  ).toBeVisible();
  await expect(page.getByText(/Sign-off threshold: \$1,000\.00/)).toBeVisible();

  await page.getByRole("button", { name: "Claims queue" }).click();
  await page.getByRole("button", { name: "Dark mode" }).click();
  await expect(page.locator("html")).toHaveAttribute("data-theme", "dark");

  await page.setViewportSize({ width: 390, height: 844 });
  const layoutCheck = await page.evaluate(() => ({
    hasOverflow:
      document.documentElement.scrollWidth >
      document.documentElement.clientWidth,
    fontFamily: getComputedStyle(document.body).fontFamily,
  }));
  expect(layoutCheck.hasOverflow).toBe(false);
  expect(layoutCheck.fontFamily).toContain("Instrument Sans");
  expect(errors).toEqual([]);
});
