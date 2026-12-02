import { expect } from "@playwright/test";
import { test } from "./pilot";

test("a paused agent exposes live activity and pays a standard approval", async ({
  page,
  pilot,
}) => {
  await page.goto("/");
  const row = page.getByRole("row", { name: /CLM-1001/ });
  await expect(row).toContainText("$420.00");

  const gate = pilot.gate();
  const running = pilot.run("CLM-1001", gate.path);
  try {
    await expect(row.getByText("In progress", { exact: true })).toBeVisible();
    await row.getByRole("link", { name: "CLM-1001" }).click();
    await expect(
      page.getByText("Read claim, policy and customer history"),
    ).toBeVisible();
    await expect(page.getByText("Read the policy wording")).toBeVisible();
    await expect(page.getByText("No decision recorded.")).toBeVisible();
    await expect(
      page.getByRole("button", { name: "Sign off and pay" }),
    ).toHaveCount(0);
  } finally {
    await gate.release();
    await running;
  }
  await expect(page.getByText("Section 3 · Trip Delay")).toBeVisible();
  await expect(
    page.getByText("Simulated payment recorded · $420.00"),
  ).toBeVisible();
  await page.reload();
  await expect(page.getByText("Recorded simulated payment")).toBeVisible();
  await page.getByRole("link", { name: "← Claims queue" }).click();
  await expect(row.getByText("Approved", { exact: true })).toBeVisible();
  await expect(row.getByText("Decided", { exact: true })).toHaveCount(0);
});

test("only eligible sign-off allows the exact over-limit simulated payment", async ({
  page,
  pilot,
  request,
}) => {
  await pilot.run("CLM-1003");
  const blocked = await request.post("/api/claims/CLM-1003/payment", {
    data: { amount_cents: 100001 },
  });
  expect(blocked.status()).toBe(409);

  await page.goto("/#/claims");
  const row = page.getByRole("row", { name: /CLM-1003/ });
  await expect(row.getByText("Waiting for sign-off")).toBeVisible();
  await row.getByRole("link").click();
  await expect(page.getByText("Unpaid", { exact: true })).toBeVisible();

  let paymentAttempts = 0;
  await page.route("**/CLM-1003/payment", async (route) => {
    paymentAttempts += 1;
    await route.continue();
  });
  await page.route(
    "**/CLM-1003/sign-off",
    async (route) => {
      await route.fulfill({ status: 409, json: { detail: "Try again." } });
    },
    { times: 1 },
  );
  await page.getByLabel("Handler", { exact: true }).selectOption("HND-01");
  const sign = page.getByRole("button", { name: "Sign off and pay" });
  await sign.click();
  await expect(page.getByRole("alert")).toContainText(
    "Could not record sign-off.",
  );
  expect(paymentAttempts).toBe(0);

  await sign.click();
  await expect(
    page.getByText("Simulated payment recorded · $1,000.01"),
  ).toBeVisible();
  expect(paymentAttempts).toBe(1);
  await pilot.restart();
  await page.reload();
  await expect(page.getByText("Signed off by Dana Whitfield")).toBeVisible();
  await expect(
    page.getByText("Simulated payment recorded · $1,000.01"),
  ).toBeVisible();
  await page.getByRole("link", { name: "← Claims queue" }).click();
  await expect(row.getByText("Approved", { exact: true })).toBeVisible();
});

test("a handler retries payment after a successful sign-off and browser reload", async ({
  page,
  pilot,
}) => {
  await pilot.run("CLM-1016");
  await page.goto("/#/claims/CLM-1016");
  await page.route(
    "**/CLM-1016/payment",
    async (route) => {
      await route.fulfill({
        status: 503,
        json: { detail: "Temporary payment failure." },
      });
    },
    { times: 1 },
  );
  await page.getByLabel("Handler", { exact: true }).selectOption("HND-01");
  await page.getByRole("button", { name: "Sign off and pay" }).click();
  await expect(page.getByRole("alert")).toContainText(
    "Could not record payment.",
  );
  await expect(page.getByText("Unpaid", { exact: true })).toBeVisible();
  await page.reload();
  await expect(page.getByText("Signed off by Dana Whitfield")).toBeVisible();
  await page.getByRole("button", { name: "Retry simulated payment" }).click();
  await expect(
    page.getByText("Simulated payment recorded · $1,900.00"),
  ).toBeVisible();
  await expect(
    page.getByRole("button", { name: "Retry simulated payment" }),
  ).toHaveCount(0);
  await expect(page.getByText("Recorded simulated payment")).toHaveCount(1);
});

test("completed rows show the decision and instructions remain read-only", async ({
  page,
  pilot,
}) => {
  await Promise.all([
    pilot.run("CLM-1002"),
    pilot.run("CLM-1013"),
    pilot.run("CLM-1015"),
  ]);
  await page.goto("/#/claims");
  await expect(
    page.getByRole("row", { name: /CLM-1013/ }).getByText("Referred"),
  ).toBeVisible();
  await expect(
    page.getByRole("row", { name: /CLM-1015/ }).getByText("Declined"),
  ).toBeVisible();
  await page.getByRole("link", { name: "CLM-1002" }).click();
  await expect(
    page.getByText("Simulated payment recorded · $1,000.00"),
  ).toBeVisible();
  await expect(
    page.getByRole("button", { name: "Sign off and pay" }),
  ).toHaveCount(0);
  await page.emulateMedia({ colorScheme: "dark" });
  await page.setViewportSize({ width: 390, height: 844 });
  await page.getByRole("link", { name: "Agent instructions" }).click();
  await expect(
    page.getByRole("heading", { name: "Agent instructions" }),
  ).toBeVisible();
  await expect(
    page.getByText(/Use the published policy wording/),
  ).toBeVisible();
  await expect(page.getByRole("textbox")).toHaveCount(0);
});
