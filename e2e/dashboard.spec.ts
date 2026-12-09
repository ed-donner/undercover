import { expect, test } from "@playwright/test";

test("displays queue, claim details, instructions, and enforces sign-off", async ({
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

  // Prepare CLM-1003 in waiting_for_sign_off state via backend API
  const startRes = await request.post(
    "http://127.0.0.1:8000/api/claims/CLM-1003/start",
  );
  expect(startRes.ok()).toBe(true);

  const stepRes = await request.post(
    "http://127.0.0.1:8000/api/claims/CLM-1003/steps",
    {
      data: {
        step_type: "tool",
        summary: "Reviewed medical records",
        detail: "Verified emergency fracture treatment in Lisbon.",
      },
    },
  );
  expect(stepRes.ok()).toBe(true);

  const decideRes = await request.post(
    "http://127.0.0.1:8000/api/claims/CLM-1003/decide",
    {
      data: {
        decision: "approve",
        payout: 3750,
        rationale:
          "Sudden emergency injury during covered trip with itemized bill.",
        policy_section: "Section 7",
      },
    },
  );
  expect(decideRes.ok()).toBe(true);

  // Confirm backend blocks payment over $1,000.00 before handler sign-off
  const blockedPay = await request.post(
    "http://127.0.0.1:8000/api/claims/CLM-1003/pay",
    { data: { amount: 3750 } },
  );
  expect(blockedPay.status()).toBe(403);

  await page.goto("/");
  await expect(page.getByText("Backend: up")).toBeVisible();
  await expect(page.getByText("Claims queue (25)")).toBeVisible();

  // Select CLM-1003 and inspect full claim details, steps, and blocked payment
  await page.getByRole("button", { name: /CLM-1003/ }).click();
  await expect(
    page.getByRole("heading", {
      name: "Hospital visit abroad after a fall, fractured wrist",
    }),
  ).toBeVisible();
  await expect(page.getByText("Reviewed medical records")).toBeVisible();
  await expect(page.getByText("Blocked pending sign-off")).toBeVisible();
  await expect(page.getByText("Hospital itemized bill")).toBeVisible();
  await expect(page.getByText("Aiko Tanaka (CUS-3003)")).toBeVisible();

  // Sign off and pay from the dashboard
  await page.getByRole("button", { name: "Sign off and pay" }).click();
  await expect(page.getByText("Paid", { exact: true })).toBeVisible();
  await expect(page.getByText("Signed off by HND-01")).toBeVisible();

  // Inspect read-only Agent instructions tab
  await page.getByRole("button", { name: "Agent instructions" }).click();
  await expect(
    page.getByRole("heading", { name: "Agent instructions (read only)" }),
  ).toBeVisible();
  await expect(page.getByText(/Sign-off threshold: \$1,000\.00/)).toBeVisible();
  await expect(
    page.getByRole("heading", { name: /Policy wording/ }),
  ).toBeVisible();

  // Toggle dark mode and verify mobile viewport has no horizontal overflow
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
