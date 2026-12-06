import { expect, test, type APIRequestContext } from "@playwright/test";

function step(name: string, kind: string, content: string) {
  return { thread_id: "e2e", kind, name, content };
}

async function post(request: APIRequestContext, path: string, data?: object) {
  return request.post(`/api/claims/${path}`, data ? { data } : {});
}

test("the claim page follows the agent at work", async ({ page, request }) => {
  await page.goto("/claims/CLM-1010");
  const status = page.locator(".title-line .badge");
  await expect(status).toHaveText("Waiting");

  await post(request, "CLM-1010/start");
  await expect(status).toHaveText("In progress");

  await post(
    request,
    "CLM-1010/steps",
    step("get_claim", "tool_call", '{"claim_id": "CLM-1010"}'),
  );
  await expect(page.getByText("Called get_claim")).toBeVisible();

  await post(request, "CLM-1010/decision", {
    decision: "approve",
    payout: 300,
    reason: "The emergency dental treatment is covered.",
    policy_section: "Section 7, Emergency Medical",
  });
  await expect(status).toHaveText("Decided");
  await expect(page.getByText("Approved", { exact: true })).toBeVisible();

  await post(request, "CLM-1010/payment", { amount: 300 });
  await post(
    request,
    "CLM-1010/steps",
    step("agent", "message", "Approved for $300.00."),
  );
  await expect(page.getByText("Paid $300.00")).toBeVisible();
  await expect(page.getByText("Approved for $300.00.")).toBeVisible();
});

test("a handler signs off a payout over the limit", async ({
  page,
  request,
}) => {
  await post(request, "CLM-1020/start");
  await post(request, "CLM-1020/decision", {
    decision: "approve",
    payout: 1350,
    reason: "Covered.",
    policy_section: "Section 5, Baggage and Personal Effects",
  });
  const refused = await post(request, "CLM-1020/payment", { amount: 1350 });
  expect(refused.status()).toBe(409);

  await page.goto("/claims/CLM-1020");
  await expect(page.locator(".title-line .badge")).toHaveText(
    "Waiting for sign-off",
  );
  await expect(
    page.getByText("Payment of $1,350.00 waiting for a handler's sign-off"),
  ).toBeVisible();
  await page.getByLabel("Handler").selectOption("HND-01");
  await page.getByRole("button", { name: "Sign off" }).click();
  await expect(
    page.getByText("Paid $1,350.00, signed off by Dana Whitfield"),
  ).toBeVisible();
  await expect(page.locator(".title-line .badge")).toHaveText("Decided");

  await page.goto("/");
  const row = page.locator("table.queue tbody tr", { hasText: "CLM-1020" });
  await expect(row.getByText("Decided")).toBeVisible();
});
