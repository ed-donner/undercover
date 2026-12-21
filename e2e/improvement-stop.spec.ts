import { expect, type Page, type Route, test } from "@playwright/test";

interface FixtureRound {
  round_id: string;
  status: string;
  stage: string;
  created_at: string;
  started_by: string;
  configuration_version: number;
  recipe_version: number;
  tried_version?: number;
  verdict_reached?: boolean;
  kept?: boolean;
  reason?: string;
  stop_reason?: string;
  cost: number;
  proposal: {
    type: string;
    instructions?: string;
    model?: string;
    reasoning_effort?: string;
    recipe?: string;
    reason?: string;
  } | null;
  history: Record<string, string>[];
  held_out_before?: Record<string, number>;
  held_out_after?: Record<string, number>;
}

interface FixtureState {
  round: FixtureRound | null;
  currentVersion: number;
  handler: { name: string; email: string; canApprove: boolean };
  startConflict: boolean;
  stopRequests: number;
}

function fixtureState(): FixtureState {
  return {
    round: null,
    currentVersion: 1,
    handler: {
      name: "Dana Whitfield",
      email: "dana.whitfield@undercover.example",
      canApprove: true,
    },
    startConflict: false,
    stopRequests: 0,
  };
}

function makeRound(status = "awaiting_approval"): FixtureRound {
  return {
    round_id: "round-stop-01",
    status,
    stage: "proposal",
    created_at: "2026-12-16T10:00:00Z",
    started_by: "Dana Whitfield",
    configuration_version: 1,
    recipe_version: 1,
    cost: 0.12,
    proposal: {
      type: "propose_change",
      instructions: "Review the policy exclusion before deciding.",
      model: "openai/gpt-6-luna",
      reasoning_effort: "low",
      reason: "The proposal addresses a repeated evaluation miss.",
    },
    history: [],
  };
}

async function mockApi(page: Page, state: FixtureState): Promise<void> {
  await page.route("**/api/**", async (route) => {
    await fulfillApi(route, state);
  });
}

async function fulfillApi(route: Route, state: FixtureState): Promise<void> {
  const { pathname } = new URL(route.request().url());
  const method = route.request().method();
  if (await handleIdentityApi(route, state, pathname)) return;
  if (await handleConfigurationApi(route, state, pathname)) return;
  if (await handleImprovementApi(route, state, pathname, method)) return;
  await route.fulfill({ status: 404, json: { detail: "Not found" } });
}

async function handleIdentityApi(
  route: Route,
  state: FixtureState,
  pathname: string,
): Promise<boolean> {
  if (pathname === "/api/auth/me") {
    await route.fulfill({
      json: {
        handler_id: "HND-01",
        name: state.handler.name,
        email: state.handler.email,
        can_approve_over_limit: state.handler.canApprove,
      },
    });
    return true;
  }
  if (pathname === "/api/claims") {
    await route.fulfill({ json: [] });
    return true;
  }
  if (pathname === "/api/runs/current") {
    await route.fulfill({ json: null });
    return true;
  }
  if (pathname === "/api/settings") {
    await route.fulfill({ json: { approval_limit: 1000 } });
    return true;
  }
  return false;
}

async function handleConfigurationApi(
  route: Route,
  state: FixtureState,
  pathname: string,
): Promise<boolean> {
  if (pathname === "/api/configuration/current") {
    await route.fulfill({
      json: {
        version: state.currentVersion,
        instructions: "Review the policy wording and claim evidence.",
        model: "openai/gpt-6-luna",
        reasoning_effort: "low",
      },
    });
    return true;
  }
  if (pathname === "/api/configuration") {
    await route.fulfill({
      json: {
        current_version: state.currentVersion,
        versions: [
          {
            version: state.currentVersion,
            instructions: "Review the policy wording and claim evidence.",
            model: "openai/gpt-6-luna",
            reasoning_effort: "low",
            held_out_scores: [],
            diff: "",
          },
        ],
      },
    });
    return true;
  }
  if (pathname === "/api/recipes") {
    await route.fulfill({ json: { current_version: 1, versions: [] } });
    return true;
  }
  return false;
}

async function handleImprovementApi(
  route: Route,
  state: FixtureState,
  pathname: string,
  method: string,
): Promise<boolean> {
  if (pathname === "/api/improvements" && method === "GET") {
    await route.fulfill({ json: state.round ? [state.round] : [] });
    return true;
  }
  if (pathname === "/api/improvements/start" && method === "POST") {
    if (state.startConflict) {
      await route.fulfill({
        status: 409,
        json: { detail: "A dispatch or evaluation is already running" },
      });
      return true;
    }
    state.round = makeRound();
    await route.fulfill({ json: state.round });
    return true;
  }
  if (
    /^\/api\/improvements\/[^/]+\/stop$/.test(pathname) &&
    method === "POST" &&
    state.round
  ) {
    state.stopRequests += 1;
    state.round.status = state.round.verdict_reached ? "complete" : "stopped";
    state.round.stage = state.round.status;
    state.round.proposal = null;
    state.round.stop_reason = "Stopped by Dana Whitfield.";
    await route.fulfill({ json: state.round });
    return true;
  }
  return false;
}

async function signIn(
  page: Page,
  email = "dana.whitfield@undercover.example",
  name = "Dana Whitfield",
): Promise<void> {
  await page.goto("/");
  await page.getByLabel("Email address").fill(email);
  await page.getByLabel("Password").fill("test-password");
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.getByText(`Signed in as ${name}`)).toBeVisible();
}

test("stopping before a verdict leaves the current version unchanged", async ({
  page,
}) => {
  const state = fixtureState();
  state.round = makeRound();
  await mockApi(page, state);
  await signIn(page);
  await page.getByRole("button", { name: "Improvement" }).click();
  await page.getByRole("button", { name: "Stop round" }).click();
  await page.getByRole("button", { name: "Confirm" }).click();
  await expect(page.getByText("Stopped by Dana Whitfield.")).toBeVisible();
  expect(state.stopRequests).toBe(1);
  await page.getByRole("button", { name: "Configuration" }).click();
  await expect(page.getByText("Current version:")).toContainText("1");
});

test("stopping after a verdict leaves the kept version in place", async ({
  page,
}) => {
  const state = fixtureState();
  state.currentVersion = 2;
  state.round = makeRound("awaiting_recipe_approval");
  state.round.tried_version = 2;
  state.round.stage = "recipe_proposal";
  state.round.verdict_reached = true;
  state.round.kept = true;
  state.round.reason = "The candidate met the objectives and beat noise.";
  state.round.proposal = {
    type: "propose_recipe",
    recipe: "Read the results and improve the recipe.",
    reason: "Make the evaluation step explicit.",
  };
  await mockApi(page, state);
  await signIn(page);
  await page.getByRole("button", { name: "Improvement" }).click();
  await expect(page.getByText("Version 2 kept")).toBeVisible();
  await page.getByRole("button", { name: "Stop round" }).click();
  await page.getByRole("button", { name: "Confirm" }).click();
  await expect(page.getByText("Stopped by Dana Whitfield.")).toBeVisible();
  expect(state.stopRequests).toBe(1);
  await page.getByRole("button", { name: "Configuration" }).click();
  await expect(page.getByText("Current version:")).toContainText("2");
});

test("shows the conflict when another work item blocks a round", async ({
  page,
}) => {
  const state = fixtureState();
  state.startConflict = true;
  await mockApi(page, state);
  await signIn(page);
  await page.getByRole("button", { name: "Improvement" }).click();
  await page.getByRole("button", { name: "Start improvement round" }).click();
  await page.getByRole("button", { name: "Confirm" }).click();
  await expect(page.getByRole("alert")).toContainText(
    "A dispatch or evaluation is already running",
  );
});

test("Marcus can inspect but cannot stop or review a round", async ({
  page,
}) => {
  const state = fixtureState();
  state.handler = {
    name: "Marcus Oyelaran",
    email: "marcus.oyelaran@undercover.example",
    canApprove: false,
  };
  state.round = makeRound();
  await mockApi(page, state);
  await signIn(page, state.handler.email, state.handler.name);
  await page.getByRole("button", { name: "Improvement" }).click();
  await expect(
    page.getByText(/Only a senior handler can start or stop rounds/),
  ).toBeVisible();
  await expect(page.getByRole("button", { name: "Stop round" })).toHaveCount(0);
  await expect(
    page.getByRole("button", { name: "Review approval" }),
  ).toHaveCount(0);
});
