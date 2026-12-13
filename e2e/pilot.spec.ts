import { type APIRequestContext, expect, test } from "@playwright/test";

// The tests play the agent's part through the API, so they never call a model.
// Each test works a different claim, so they can run in any order.

async function decide(
  request: APIRequestContext,
  claimId: string,
  decision: string,
  payout: number,
) {
  expect((await request.post(`/api/claims/${claimId}/start`)).ok()).toBe(true);
  const response = await request.post(`/api/claims/${claimId}/decision`, {
    data: {
      decision,
      payout,
      reasons: `The ${decision} reasons for ${claimId}.`,
      policy_section: "9. General exclusions",
    },
  });
  expect(response.ok()).toBe(true);
}

test("the queue lists every claim and counts them by state", async ({
  page,
  request,
}) => {
  await page.goto("/");
  await expect(page.getByRole("link", { name: /^CLM-/ })).toHaveCount(25);
  const decided = page
    .getByRole("region", { name: "Claims by state" })
    .locator("div")
    .filter({ hasText: "Decided" });
  await expect(decided).toHaveText(/^\d+Decided$/);
  const before = Number.parseInt((await decided.textContent()) ?? "", 10);

  await decide(request, "CLM-1004", "decline", 0);
  await expect(decided).toHaveText(`${String(before + 1)}Decided`);
  await expect(
    page.getByRole("row").filter({ hasText: "CLM-1004" }),
  ).toContainText("Declined");
});

test("the agent's steps appear on the claim as it works", async ({
  page,
  request,
}) => {
  await page.goto("/#/claims/CLM-1003");
  await expect(
    page.getByText("The agent has not worked this claim yet."),
  ).toBeVisible();

  await request.post("/api/claims/CLM-1003/start");
  for (const [kind, text] of [
    ["tool_call", "get_claim {}"],
    ["tool_result", "get_claim\nHospital visit abroad"],
    ["message", "Referred for a missing medical record."],
  ]) {
    await request.post("/api/claims/CLM-1003/steps", {
      data: { thread_id: "CLM-1003-e2e", kind, text },
    });
  }
  const steps = page.getByRole("listitem");
  await expect(steps).toHaveText([
    "Callsget_claim {}",
    /^Gets backget_claim\s+Hospital visit abroad$/,
    "SaysReferred for a missing medical record.",
  ]);
  await expect(page.getByText("Run CLM-1003-e2e")).toBeVisible();
});

test("a payout over $1,000 waits for a handler to sign off", async ({
  page,
  request,
}) => {
  await decide(request, "CLM-1008", "approve", 1250);
  const payment = await request.post("/api/claims/CLM-1008/payment", {
    data: { amount: 1250 },
  });
  expect(payment.status()).toBe(403);

  await page.goto("/#/claims/CLM-1008");
  await expect(
    page.getByText("Waiting for sign-off", { exact: true }),
  ).toBeVisible();
  await expect(
    page.getByText(/payment waits for a handler's sign-off/),
  ).toBeVisible();

  await page
    .getByLabel("Signed off by")
    .selectOption({ label: "Dana Whitfield" });
  await page.getByRole("button", { name: "Sign off and pay" }).click();
  await expect(
    page.getByText(/^Paid \$1,250\.00 on .*, signed off by Dana Whitfield$/),
  ).toBeVisible();
  await expect(page.getByText("Decided", { exact: true })).toBeVisible();
});

test("a declined claim shows its reasons and section, with no sign-off", async ({
  page,
  request,
}) => {
  await decide(request, "CLM-1010", "decline", 0);
  await page.goto("/#/claims/CLM-1010");
  await expect(page.getByText("Declined", { exact: true })).toBeVisible();
  await expect(
    page.getByText("The decline reasons for CLM-1010."),
  ).toBeVisible();
  await expect(
    page.getByText("Policy section: 9. General exclusions"),
  ).toBeVisible();
  await expect(
    page.getByRole("button", { name: "Sign off and pay" }),
  ).toHaveCount(0);
});

test("the instructions are shown, read only", async ({ page }) => {
  await page.goto("/#/instructions");
  await expect(page.getByText(/^# The UnderCover Agent/)).toBeVisible();
  await expect(page.getByRole("textbox")).toHaveCount(0);
});
