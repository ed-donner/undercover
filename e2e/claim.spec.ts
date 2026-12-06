import { type APIRequestContext, expect, test } from "@playwright/test";
import { BACKEND } from "../playwright.config";

async function post(request: APIRequestContext, path: string, data: object) {
  return request.post(`${BACKEND}/api/claims/${path}`, { data });
}

test("a declined claim shows its decision and the agent's steps", async ({
  page,
  request,
}) => {
  await post(request, "CLM-1001/start", { thread_id: "e2e-1" });
  await post(request, "CLM-1001/steps", {
    kind: "action",
    text: "Reading claim CLM-1001",
  });
  await post(request, "CLM-1001/decision", {
    decision: "decline",
    payout: 0,
    reason: "The delay is not covered.",
    policy_section: "Section 3. Trip Delay",
  });

  await page.goto("/#/claims/CLM-1001");
  const decision = page.getByLabel("Decision");
  await expect(decision.getByText("Declined")).toBeVisible();
  await expect(decision.getByText("The delay is not covered.")).toBeVisible();
  await expect(decision.getByText("Section 3. Trip Delay")).toBeVisible();
  await expect(
    page.getByLabel("Agent's steps").getByText("Reading claim CLM-1001"),
  ).toBeVisible();
  await expect(page.locator(".claim-head").getByText("Decided")).toBeVisible();
});

test("a handler signs off a payout over $1,000", async ({ page, request }) => {
  await post(request, "CLM-1003/start", { thread_id: "e2e-2" });
  await post(request, "CLM-1003/decision", {
    decision: "approve",
    payout: 3800,
    reason: "The fall is covered.",
    policy_section: "Section 7. Emergency Medical",
  });
  const refused = await post(request, "CLM-1003/payment", { amount: 3800 });
  expect(refused.status()).toBe(403);

  await page.goto("/#/claims/CLM-1003");
  await expect(
    page.locator(".claim-head").getByText("Waiting for sign-off"),
  ).toBeVisible();
  await page
    .getByLabel("Signing off as")
    .selectOption({ label: "Dana Whitfield" });
  await page
    .getByRole("button", { name: "Sign off and pay $3,800.00" })
    .click();

  await expect(
    page.getByText(/Paid \$3,800\.00 on .*, signed off by Dana Whitfield/),
  ).toBeVisible();
  await expect(page.locator(".claim-head").getByText("Decided")).toBeVisible();
  await expect(page.getByRole("button", { name: /Sign off/ })).toHaveCount(0);
});
