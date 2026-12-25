import { execFile } from "node:child_process";
import { promisify } from "node:util";
import { expect, test } from "@playwright/test";

const execute = promisify(execFile);
const backend = "http://127.0.0.1:8001";

function processClaim(
  id: string,
  payout: string,
  outcome = "approve",
  options: { slow?: boolean; retry?: boolean; fail?: boolean } = {},
) {
  return execute(
    "uv",
    [
      "run",
      "-m",
      "agent.tests.smoke",
      id,
      payout,
      outcome,
      ...(options.slow ? ["--slow"] : []),
      ...(options.retry ? ["--retry"] : []),
      ...(options.fail ? ["--fail"] : []),
    ],
    {
      env: {
        ...process.env,
        BACKEND_URL: backend,
        OPENROUTER_API_KEY: "stub-only",
      },
    },
  );
}

test("queue, instructions and live stub-agent progress without refresh", async ({
  page,
}) => {
  await page.goto("/");
  await expect(page.getByRole("button", { name: /^CLM-1001/ })).toBeVisible();
  await page.getByRole("button", { name: "Agent instructions" }).click();
  await expect(
    page.getByRole("region", { name: "Agent instructions" }),
  ).toContainText("policy wording alone");
  await page.getByRole("button", { name: "Agent instructions" }).click();
  await page.getByRole("button", { name: /^CLM-1001/ }).click();
  await expect(
    page.getByRole("heading", { name: "Claim evidence" }),
  ).toBeVisible();
  const processing = processClaim("CLM-1001", "1000.00", "approve", {
    slow: true,
  });
  await expect(
    page.getByText("The agent is working on this claim."),
  ).toBeVisible();
  await expect(
    page.getByRole("list", { name: "Claim activity" }),
  ).toContainText("GET /api/claims/CLM-1001");
  const result = await processing;
  expect(result.stdout).toContain("CLM-1001: approve");
  await expect(page.getByText("Paid $1,000.00 (simulated)")).toBeVisible();
  await expect(page.getByRole("button", { name: /^CLM-1001/ })).toContainText(
    "Decided",
  );
  await expect(
    page.getByRole("region", { name: "Payment controls" }),
  ).toHaveCount(0);
});

test("larger approval blocks payment until handler sign-off", async ({
  page,
  request,
}) => {
  await processClaim("CLM-1002", "1000.01");
  const current = await request.get(`${backend}/api/claims/CLM-1002`);
  const claim = (await current.json()) as { thread_id: string };
  const blocked = await request.post(`${backend}/api/claims/CLM-1002/payment`, {
    data: { amount: "1000.01", decision_thread_id: claim.thread_id },
  });
  expect(blocked.status()).toBe(409);
  await page.goto("/");
  await page.getByRole("button", { name: /^CLM-1002/ }).click();
  const controls = page.getByRole("region", { name: "Payment controls" });
  await expect(controls).toContainText("Handler sign-off required");
  await expect(page.getByText("Unpaid")).toBeVisible();
  await expect(
    page.getByRole("button", { name: "Sign off and pay" }),
  ).toBeDisabled();
  await page.getByLabel("Eligible handler").selectOption("HND-01");
  await page.getByRole("button", { name: "Sign off and pay" }).click();
  await expect(page.getByText("Paid $1,000.01 (simulated)")).toBeVisible();
  await expect(page.getByText(/Signed off by HND-01/)).toBeVisible();
  const activity = await request.get(`${backend}/api/claims/CLM-1002/activity`);
  const events = (await activity.json()) as { kind: string }[];
  expect(events.filter((event) => event.kind === "payment")).toHaveLength(1);
});

for (const [id, outcome] of [
  ["CLM-1003", "decline"],
  ["CLM-1004", "refer"],
]) {
  test(`${outcome} has no payment controls`, async ({ page }) => {
    await processClaim(id, "0.00", outcome);
    await page.goto("/");
    await page.getByRole("button", { name: new RegExp(`^${id}`) }).click();
    await expect(page.getByText(outcome, { exact: true })).toBeVisible();
    await expect(page.getByText("Unpaid")).toBeVisible();
    await expect(
      page.getByRole("region", { name: "Payment controls" }),
    ).toHaveCount(0);
  });
}

test("failed sign-off and payment retry retain recorded sign-off", async ({
  page,
  request,
}) => {
  await processClaim("CLM-1005", "1100.00");
  await page.goto("/");
  await page.getByRole("button", { name: /^CLM-1005/ }).click();
  await page.getByLabel("Eligible handler").selectOption("HND-02");
  await page.route(
    "**/api/claims/CLM-1005/sign-off",
    (route) =>
      route.fulfill({ status: 409, json: { detail: "Test sign-off failure" } }),
    { times: 1 },
  );
  await page.getByRole("button", { name: "Sign off and pay" }).click();
  await expect(page.getByRole("alert")).toContainText("409");
  await page.route(
    "**/api/claims/CLM-1005/payment",
    (route) =>
      route.fulfill({ status: 503, json: { detail: "Test payment failure" } }),
    { times: 1 },
  );
  await page.getByRole("button", { name: "Sign off and pay" }).click();
  await expect(page.getByRole("alert")).toContainText("503");
  await expect(page.getByText(/Signed off by HND-02/)).toBeVisible();
  await page.getByRole("button", { name: "Retry payment" }).click();
  await expect(page.getByText("Paid $1,100.00 (simulated)")).toBeVisible();
  const activity = await request.get(`${backend}/api/claims/CLM-1005/activity`);
  const events = (await activity.json()) as { kind: string }[];
  expect(events.filter((event) => event.kind === "sign_off")).toHaveLength(1);
  expect(events.filter((event) => event.kind === "payment")).toHaveLength(1);
});

test("failed claim retries through CLI with visible history and human sign-off", async ({
  page,
  request,
}) => {
  await expect(
    processClaim("CLM-1007", "0.00", "refer", { fail: true }),
  ).rejects.toThrow("failed");
  const initial = await request.get(`${backend}/api/claims/CLM-1007`);
  const failed = (await initial.json()) as {
    thread_id: string;
    run_failed: boolean;
  };
  expect(failed.run_failed).toBe(true);
  await page.goto("/");
  await page.getByRole("button", { name: /^CLM-1007/ }).click();
  const activity = page.getByRole("list", { name: "Claim activity" });
  await expect(activity).toContainText("run failure");
  const processing = processClaim("CLM-1007", "1000.01", "approve", {
    retry: true,
    slow: true,
  });
  await expect(activity).toContainText("retry requested");
  await expect(activity).toContainText(`Retry of thread ${failed.thread_id}`);
  const completed = await processing;
  expect(completed.stdout).toContain("approve");
  await expect(
    page.getByRole("heading", { name: "Handler sign-off required" }),
  ).toBeVisible();
  const currentResponse = await request.get(`${backend}/api/claims/CLM-1007`);
  const current = (await currentResponse.json()) as { thread_id: string };
  expect(current.thread_id).not.toBe(failed.thread_id);
  await expect(activity).toContainText(current.thread_id);
  await page.getByLabel("Eligible handler").selectOption("HND-01");
  await page.getByRole("button", { name: "Sign off and pay" }).click();
  await expect(page.getByText("Paid $1,000.01 (simulated)")).toBeVisible();
  await expect(
    processClaim("CLM-1007", "1000.01", "approve", { retry: true }),
  ).rejects.toThrow("not eligible");
  const eventsResponse = await request.get(
    `${backend}/api/claims/CLM-1007/activity`,
  );
  const events = (await eventsResponse.json()) as {
    kind: string;
    thread_id: string;
  }[];
  expect(
    events
      .filter((event) => event.kind === "run_started")
      .map((event) => event.thread_id),
  ).toEqual([failed.thread_id, current.thread_id]);
  expect(events.filter((event) => event.kind === "payment")).toHaveLength(1);
});

for (const [id, outcome] of [
  ["CLM-1008", "decline"],
  ["CLM-1009", "refer"],
]) {
  test(`another failed attempt needs explicit retry before ${outcome}`, async ({
    page,
    request,
  }) => {
    await expect(
      processClaim(id, "0.00", outcome, { fail: true }),
    ).rejects.toThrow("failed");
    const firstResponse = await request.get(`${backend}/api/claims/${id}`);
    const first = (await firstResponse.json()) as { thread_id: string };
    await expect(
      processClaim(id, "0.00", outcome, { retry: true, fail: true }),
    ).rejects.toThrow("retry failed");
    const secondResponse = await request.get(`${backend}/api/claims/${id}`);
    const second = (await secondResponse.json()) as {
      thread_id: string;
      run_failed: boolean;
    };
    expect(second.thread_id).not.toBe(first.thread_id);
    expect(second.run_failed).toBe(true);
    const stale = await request.post(`${backend}/api/claims/${id}/retry`, {
      data: { failed_thread_id: first.thread_id, thread_id: `stale-${id}` },
    });
    expect(stale.status()).toBe(409);
    await processClaim(id, "0.00", outcome, { retry: true });
    await page.goto("/");
    await page.getByRole("button", { name: new RegExp(`^${id}`) }).click();
    await expect(page.getByText(outcome, { exact: true })).toBeVisible();
    await expect(
      page.getByRole("region", { name: "Payment controls" }),
    ).toHaveCount(0);
    await expect(
      processClaim(id, "0.00", outcome, { retry: true }),
    ).rejects.toThrow("not eligible");
    const eventsResponse = await request.get(
      `${backend}/api/claims/${id}/activity`,
    );
    const events = (await eventsResponse.json()) as { kind: string }[];
    expect(events.filter((event) => event.kind === "run_failure")).toHaveLength(
      2,
    );
    expect(
      events.filter((event) => event.kind === "retry_requested"),
    ).toHaveLength(2);
    expect(events.filter((event) => event.kind === "decision")).toHaveLength(1);
  });
}

for (const [id, outcome, paymentText] of [
  ["CLM-1010", "approve", "Paid $1,000.00 (simulated)"],
  ["CLM-1012", "decline", "Unpaid"],
  ["CLM-1013", "refer", "Unpaid"],
]) {
  test(`dashboard starts ${id} and displays its ${outcome} decision`, async ({
    page,
  }) => {
    await page.goto("/");
    await page.getByRole("button", { name: new RegExp(`^${id}`) }).click();
    const response = page.waitForResponse(
      (result) =>
        result.url().endsWith(`/api/claims/${id}/process`) &&
        result.request().method() === "POST",
    );
    await page.getByRole("button", { name: `Process claim ${id}` }).click();
    expect((await response).status()).toBe(202);
    await expect(
      page.getByRole("button", { name: `Process claim ${id}` }),
    ).toHaveCount(0);
    await expect(
      page.getByText("The agent is working on this claim."),
    ).toBeVisible();
    await expect(
      page.getByRole("list", { name: "Claim activity" }),
    ).toContainText("GET /api/claims/");
    await expect(page.getByText(outcome, { exact: true })).toBeVisible();
    await expect(page.getByText(paymentText)).toBeVisible();
    await expect(
      page.getByRole("region", { name: "Payment controls" }),
    ).toHaveCount(0);
    await page.reload();
    await expect(
      page.getByRole("button", { name: `Process claim ${id}` }),
    ).toHaveCount(0);
    await expect(
      page.getByRole("button", { name: new RegExp(`^${id}`) }),
    ).toContainText("Decided");
  });
}

test("dashboard-started larger approval still requires handler sign-off", async ({
  page,
  request,
}) => {
  await page.goto("/");
  await page.getByRole("button", { name: /^CLM-1011/ }).click();
  await page.getByRole("button", { name: "Process claim CLM-1011" }).click();
  await expect(
    page.getByRole("heading", { name: "Handler sign-off required" }),
  ).toBeVisible();
  const response = await request.get(`${backend}/api/claims/CLM-1011`);
  const claim = (await response.json()) as { thread_id: string };
  const blocked = await request.post(`${backend}/api/claims/CLM-1011/payment`, {
    data: { amount: "1000.01", decision_thread_id: claim.thread_id },
  });
  expect(blocked.status()).toBe(409);
  await page.getByLabel("Eligible handler").selectOption("HND-02");
  await page.getByRole("button", { name: "Sign off and pay" }).click();
  await expect(page.getByText("Paid $1,000.01 (simulated)")).toBeVisible();
  await expect(page.getByText(/Signed off by HND-02/)).toBeVisible();
});

test("failed dashboard run remains visible without a processing rerun button", async ({
  page,
  request,
}) => {
  await page.goto("/");
  await page.getByRole("button", { name: /^CLM-1014/ }).click();
  await page.getByRole("button", { name: "Process claim CLM-1014" }).click();
  await expect(
    page.getByRole("list", { name: "Claim activity" }),
  ).toContainText("Agent run failed");
  const response = await request.get(`${backend}/api/claims/CLM-1014`);
  const claim = (await response.json()) as {
    run_failed: boolean;
    decision: unknown;
    payment: unknown;
    state: string;
  };
  expect(claim.run_failed).toBe(true);
  expect(claim.state).toBe("in_progress");
  expect(claim.decision).toBeNull();
  expect(claim.payment).toBeNull();
  await expect(
    page.getByRole("button", { name: "Process claim CLM-1014" }),
  ).toHaveCount(0);
});

test("configuration error leaves the claim waiting and displays request feedback", async ({
  page,
  request,
}) => {
  await page.goto("/");
  await page.getByRole("button", { name: "Process claim CLM-1015" }).click();
  const group = page.getByRole("group", { name: "Processing CLM-1015" });
  await expect(group.getByRole("alert")).toContainText("HTTP 503");
  await expect(group.getByRole("button")).toBeEnabled();
  const response = await request.get(`${backend}/api/claims/CLM-1015`);
  const claim = (await response.json()) as {
    state: string;
    thread_id: unknown;
  };
  expect(claim.state).toBe("waiting");
  expect(claim.thread_id).toBeNull();
});

test("concurrent processing requests start one background attempt", async ({
  page,
  request,
}) => {
  const responses = await Promise.all([
    request.post(`${backend}/api/claims/CLM-1016/process`),
    request.post(`${backend}/api/claims/CLM-1016/process`),
  ]);
  expect(
    responses.map((response) => response.status()).sort((a, b) => a - b),
  ).toEqual([202, 409]);
  await page.goto("/");
  await page.getByRole("button", { name: /^CLM-1016/ }).click();
  await expect(page.getByText("Paid $1,000.00 (simulated)")).toBeVisible();
  const response = await request.get(`${backend}/api/claims/CLM-1016/activity`);
  const events = (await response.json()) as { kind: string }[];
  expect(events.filter((event) => event.kind === "run_started")).toHaveLength(
    1,
  );
  expect(events.filter((event) => event.kind === "decision")).toHaveLength(1);
  expect(events.filter((event) => event.kind === "payment")).toHaveLength(1);
});

test("keyboard processing works on a narrow screen without overflow", async ({
  page,
}) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/");
  const button = page.getByRole("button", { name: "Process claim CLM-1017" });
  await button.focus();
  await button.press("Enter");
  await expect(button).toHaveCount(0);
  await page.getByRole("button", { name: /^CLM-1017/ }).click();
  await expect(page.getByText("refer", { exact: true })).toBeVisible();
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= window.innerWidth,
    ),
  ).toBe(true);
});

test("queue-mode CLI persists its waiting claim and then reports an empty queue", async ({
  page,
  request,
}) => {
  const response = await request.get(`${backend}/api/claims`);
  const claims = (await response.json()) as {
    claim_id: string;
    state: string;
  }[];
  for (const claim of claims.filter(
    (item) => item.state === "waiting" && item.claim_id !== "CLM-1006",
  )) {
    const reserved = await request.post(
      `${backend}/api/claims/${claim.claim_id}/start`,
      { data: { thread_id: `smoke-reserved-${claim.claim_id}` } },
    );
    expect(reserved.ok()).toBe(true);
  }
  const result = await execute(
    "uv",
    ["run", "-m", "agent.tests.smoke", "CLM-1006", "0.00", "refer", "--queue"],
    {
      env: {
        ...process.env,
        BACKEND_URL: backend,
        OPENROUTER_API_KEY: "stub-only",
      },
    },
  );
  expect(result.stdout.trim()).toMatch(/^CLM-1006: refer;/);
  await page.goto("/");
  await page.getByRole("button", { name: /^CLM-1006/ }).click();
  await expect(page.getByText("refer", { exact: true })).toBeVisible();
  await expect(
    page.getByRole("list", { name: "Claim activity" }),
  ).toContainText("Decision recorded: refer");
  const empty = await execute("uv", ["run", "-m", "agent"], {
    env: { ...process.env, BACKEND_URL: backend },
  });
  expect(empty.stdout.trim()).toBe("No waiting claims.");
});
